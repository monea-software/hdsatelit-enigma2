# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsAsistenta.py: "Asistenta de la distanta", versiunea 1, pentru oricine. Oprita din fabrica; nu ruleaza nimic,
# nicio cheie, nicio legatura pana nu o porneste omul: Meniu > Setari > Asistenta de la distanta (ecranul
# Screens/HdsAsistenta.py: alegi durata si apesi Start; INFO arata termenii) sau din pagina web
# /assistance (aceeasi pagina). O singura logica pentru receptor si pentru web.
# Modelul vine din Tools.HardwareInfo, versiunea din programul de testeri,
# fara sa ceara inscrierea in program. Din 0.6.21 se trimit
# si amprenta receptorului, iar la un beta tester inscris si inscrierea (8 cifre) si numele (_cine, spuse in
# informare: TEXT_CINE), ca echipa sa stie cine cere ajutor.
#
# Cum merge (fara tunel, fara shell): dupa consimtamant, receptorul se inregistreaza prin HTTPS la serverul HD Satelit,
# primeste un cod de 6 cifre si intreaba din cateva in cateva secunde daca are o cerere. Codul ramane intern, intre
# receptor, server si echipa (serverul trimite echipei un anunt cu el si cu "Cu ce te ajutam?"); omului nu i se arata
# nicaieri. O cerere e numai una din catalogul fix (Components/HdsAsistentaCatalog.py), SEMNATA cu cheia noastra;
# cheia publica sta in pachet (CHEI_ASISTENTA), nu vine de la server, deci un server spart nu poate cere nimic.
# Fiecare cerere si raspuns apar pe ecranul omului (jurnalul sesiunii) si in web. Pe receptor se scriu numai dosarul
# temporar al sesiunii (jurnalul) si fisierul ei de stare (STARE_FISIER), sterse amandoua la oprire, si (din 0.6.21)
# copia setarilor facuta cand intra echipa (DOSAR_COPIE, „Pune înapoi cum era”, ramane dupa oprire). Durata: aleasa de
# om pe pagina de pornire si in web (DURATE_MIN: 2 ore, implicit, 24 de ore, o saptamana, o luna, permanent) si
# schimbata oricand cat e pornita (schimbaDurata, socotita de atunci; serverul afla ora noua prin POST durata); echipa
# intra oricand cat e pornita si serverul pastreaza cererea in asteptare. Se opreste oricand (o tasta, pagina web,
# banda din web) si singura la sfarsitul duratei alese (niciodata la "permanent").
#
# Cererea semnata: octetii EXACTI ai JSON-ului {"args":[...],"id":...,"n":...,"op":...,"seq":N} (chei sortate, fara spatii),
# semnati pe PC cu cheia operator, stocati verbatim pe server, verificati aici cu Components/HdsSemnatura.verifica
# (scop „asistenta-cerere"), apoi parsati. Receptorul refuza: id != id-ul sesiunii, seq <= ultimul vazut, op in afara
# catalogului, argumente care pica tiparul. Fara termen pe ceasul receptorului (id de sesiune + seq ajung impotriva
# reluarii unei cereri vechi).
#
# Firul: inregistrarea, intrebarea serverului si rularea operatiilor merg pe un fir separat, ca sa nu tina interfata;
# serverul se intreaba des (PAS_INTREBARE_S) cat e ceva de facut si rar (PAS_RAR_S) dupa ACTIV_S fara nimic, ca o
# asistenta pornita o luna sau permanent sa nu incarce reteaua. Starea sesiunii (id, secretul de la server, ora de
# sfarsit) sta in STARE_FISIER, pe disc: dupa o repornire a interfetei SAU a receptorului intreg, mytest.py reia firul
# cu aceeasi durata si aceeasi ora de sfarsit, iar semnul reapare (nimic pornit din fabrica: fisierul exista numai cat
# omul a pornit-o). Partea de sus nu importa nimic din enigma2: probele de pe PC dau stratul HTTP (_RETEA) si ceasul
# (_acum, _oraPerete) lor.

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


# ---------------------------------------------------------------- cheile noastre si serverul

# cheile publice HD Satelit (Ed25519) cu care se semneaza cererile Asistentei; vin in pachet, se schimba prin
# actualizare (o cheie noua sau o revocare = un rand aici). Partea privata a cheii operatorului sta numai pe
# calculatorul echipei (unelte/asistenta/fa_chei_operator.py), niciodata in depozit, in imagine sau pe server.
CHEI_ASISTENTA = (
	("2b7f1de656d7370f", "1725406d53f66fbc6a78f2d461e42786d4da33b698cd467f7afd4318c1664291", "principala"),
)
REVOCATE_ASISTENTA = ()
SCOP_CERERE = "asistenta-cerere"

SERVER = "https://stb.hdsatelit.com/asistenta/v1/"
# jurnalul sesiunii (in memorie si aici; se sterge la oprire)
DOSAR_SESIUNE = "/tmp/hds-asistenta"
# starea sesiunii pornite (id, secretul de la server, durata, ora de sfarsit), 0600, ca asistenta pornita pentru mult
# timp sau permanent sa ramana pornita si dupa repornirea receptorului; se sterge la oprire
DOSAR_STARE = "/home/root/hds-asistenta"
STARE_FISIER = os.path.join(DOSAR_STARE, "stare.json")
CIORNA_INCEPUT_FISIER = os.path.join(DOSAR_STARE, "cerere-inceput.json")
# concluziile echipei (op "concluzii"): ultimele primite, cu ora si sesiunea; raman dupa oprire, ca omul sa le
# poata reciti (ecranul asistentei si pagina web); fiecare concluzie noua o inlocuieste pe cea de dinainte
CONCLUZII_FISIER = os.path.join(DOSAR_STARE, "concluzii.json")
CONCLUZII_MAX = 2000
# „Pune înapoi cum era” (0.6.21): copia setarilor (Components/HdsCopieSetari.fa_copia) facuta o data pe sesiune, cand
# echipa intra (starea "conectat"), inaintea primei cereri, aici, in memoria receptorului (in afara DOSAR_STARE). O
# singura copie de asistenta pe receptor: dosarul intreg se sterge inaintea celei noi. Ramane dupa oprire, ca omul sa
# poata pune setarile inapoi oricand (ecranul asistentei si pagina web); punerea o face enigma2.sh
# (HdsCopieSetari.pornire, care verifica toata copia) la repornirea interfetei. Pachetele instalate sau scoase in
# sesiune NU intra in v1: le scoate echipa, cu op "dezinstaleaza".
DOSAR_COPIE = "/home/root/hds-asistenta-copie"
# 0.7.7 (asistenta 594572: omul a apasat Albastru la 3 minute dupa Start, inainte ca echipa sa schimbe ceva; interfata a
# repornit si a pus la loc copia facuta chiar atunci, fara niciun folos). Copia de la intrarea echipei e insotita de
# semnul acesta (in DOSAR_COPIE, scris inaintea copiei), iar prima cerere de control din sesiune (taste, text, zap, o
# setare, o instalare, o dezinstalare, o repornire) il sterge inainte sa ruleze (_scoateSemnul). Cat semnul exista,
# "Pune înapoi cum era" nu apare si nu se poate cere: Albastru pe ecranul asistentei si pe pagina de pornire, cardul din
# pagina web (toate prin stareCopie) si cerePunereaInapoi. O copie fara semn (facuta inainte de 0.7.7) ramane ca pana
# acum. Semnul sta langa copie, deci ramane si dupa oprire, iar copia sesiunii urmatoare il pune din nou.
SEMN_FARA_SCHIMBARI = "fara-schimbari"
IMAGE_VERSION = "/etc/image-version"

PROTOCOL = 1
# versiunea textului de informare aratat omului (scrisa in prima linie a jurnalului sesiunii); se schimba odata cu el
# Regula curenta: toate meniurile sunt vizibile; valorile conturilor nu pleaca spre echipa.
# v8 (0.6.21): informarea spune si ce trimite _cine (TEXT_CINE)
# v10 (0.7.8): TEXT_DURATE spune ca omul alege durata (de la 2 ore la permanent) si o poate schimba cat e pornita
VERSIUNE_TEXT = 10
# durate alese de om (minute), singurele aratate pe pagina de pornire, pe ecranul asistentei si in web: 2 ore (implicit),
# 24 de ore, o saptamana, o luna, permanent (DURATA_PERMANENTA: fara sfarsit, pana o opreste omul)
DURATA_PERMANENTA = 0
DURATE_MIN = (120, 1440, 10080, 43200, DURATA_PERMANENTA)
DURATA_IMPLICITA_MIN = 120
# primite si din urma (o sesiune reluata dintr-un fisier de stare vechi, o pagina web veche): si 12 ore (0.6.12-0.7.7)
# si cele de pana la 0.6.11 (30 de minute, o ora, 4 ore); serverul le primeste pe toate
DURATE_PRIMITE = DURATE_MIN + (30, 60, 240, 720)
# B: asistenta completa (citirile, probele si controlul: tastele telecomenzii, textul in campuri, setarile, canalele,
# instalarile din feed, repornirea), singura care se porneste din 0.6.16 (citirea fara control e a programului Beta
# tester); A ("numai citiri") ramane numai pentru o sesiune reluata dintr-un fisier de stare vechi
NIVELE = ("A", "B")
NIVEL_PORNIRE = "B"
PAS_INTREBARE_S = 3                    # cat de des intreaba serverul cat e ceva de facut
PAS_RAR_S = 30                         # cat de des, dupa ACTIV_S fara nicio cerere (asistenta pornita mult timp)
ACTIV_S = 10 * 60
TIMP_CERERE_S = 20
# Cat asteapta bucla sesiunii o cerere a echipei (AS53, asistenta 594572, TODO 16.11 17:30: receptorul a tacut imediat dupa
# o cerere, iar echipa nu putea sti daca s-a agatat in ea sau a pierdut reteaua). Cererea ruleaza pe firul ei; dupa termen
# echipa primeste "(timp depasit ...)" si bucla merge mai departe, iar raspunsul tarziu al cererii nu mai pleaca.
# Citirile au in broker termenele lor de 10-50 s; opkg are TERMEN_OPKG_S; comanda, intrebarea si imaginea vie isi spun
# singure cat dureaza (argumentul lor), deci termenul lor e acela plus TERMEN_CERERE_MARJA_S.
TERMEN_CERERE_S = 180
TERMEN_CERERE_MARJA_S = 60
OPERATII_OPKG = ("instaleaza", "dezinstaleaza", "repara-actualizarea", "repara-buchetele")
# op -> (pozitia argumentului cu secundele, valoarea lui cand lipseste)
ARGUMENT_DURATA = {"comanda": (1, 60), "intrebare": (2, 180), "imagine-vie": (0, 5)}
RASPUNS_SERVER_MAX = 512 * 1024
TIMP_DNS_PORNIRE_S = 2
TIMP_HTTPS_PORNIRE_S = 3
# un salt al ceasului peretelui fata de cel monoton mai mare de atat intre doua citiri muta si ora de sfarsit a sesiunii
# (Sesiune._urmeazaCeasul)
SALT_CEAS_S = 2
# 0.7.8 (ASL): de ce a tacut sau s-a oprit o sesiune cand nu firul ei a oprit-o. Randul "oprita: ..." (ASX) spune numai
# opririle facute de fir (omul, termenul, o eroare); o cadere a interfetei, o repornire (a interfetei sau a receptorului),
# termenul trecut cat interfata era oprita sau serverul de neatins nu lasau nicio urma, iar sesiunea reluata se
# raporta la fel ca una care n-a fost niciodata intrerupta. Acum: mytest.py pune la iesire semnul iesirii (laIesire:
# codul cerut, Screens/Standby.QUIT_*) in fisierul de stare; reia() afla din el (sau din lipsa lui) cauza: iesirea
# ceruta, caderea interfetei (fara semn, dosarul din /tmp inca exista) sau receptorul repornit fara iesire (fara semn,
# /tmp gol). Cauzele se tin in fisierul de stare (RELUARI_MAX) si pleaca la POST inchide in "reluari", iar ultima si in
# "motiv" (serverul de pana la 0.7.8 pastreaza din corp numai motiv, secunde si seq). Textele sunt numai pentru jurnal si
# echipa (ASCII, tiparul motivului de pe server), omul nu vede nimic nou.
CAUZE_IESIRE = {1: "oprirea receptorului", 2: "repornirea receptorului", 3: "repornirea interfetei",
	5: "eroare la pornire", 42: "actualizare"}
CAUZA_CADERE = "cadere a interfetei"
CAUZA_FARA_IESIRE = "receptor repornit fara iesire"
CAUZA_NECUNOSCUTA = "necunoscut"
RELUARI_MAX = 10
MOTIV_MAX = 60
# cand fisierul de stare a ramas dupa termen (interfata sau receptorul oprit pana dupa sfarsitul ales): POST inchide pe un
# fir separat, cu reincercari cat reteaua nu e inca pornita (secundele dintre incercari)
PAUZE_INCHIDE_S = (10, 20, 30)

# starile sesiunii
OPRIT, VERIFICARE, INREGISTRARE, ASTEAPTA, CONECTAT, SE_OPRESTE = (
	"oprit", "verificare", "inregistrare", "asteapta", "conectat", "se-opreste")


def _jurnal(text):
	print("[HdsAsistenta] %s" % text)


def _t(text):
	# textul gol ramane gol: gettext da pentru "" antetul catalogului (Project-Id-Version ...), care ajungea ca eroare de
	# pornire pe ecranul asistentei oprite si in pagina web (stare(), ERORI_PORNIRE.get(..., ""))
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def N_(text):
	"""Marcaj pentru xgettext (--keyword=N_): textele se traduc la folosire."""
	return text


TIMP_ASTEAPTA_INTERNET_S = 300
PAS_ASTEAPTA_INTERNET_S = 10
TEXT_ASTEAPTA_INTERNET = N_("Waiting for internet. I will retry automatically...")
TEXT_OPTIUNE_INTERNET = N_("Wait up to five minutes for internet when starting assistance")
# PZR0512A (05.12.2026, serverul asistentei blocat 16:43-17:45): cand serverul nostru nu raspunde la pornire (dupa ce DNS a
# mers), sesiunea nu se mai opreste cu „verifica internetul”, ca omul sa apese iar si sa lase pe server inca o sesiune (un
# receptor a lasat 22), ci ramane aceeasi si reincearca singura, rar si tot mai rar, cel mult TIMP_ASTEAPTA_SERVER_S, cu
# acelasi numar intamplator; o apasare noua pe Start gaseste asistenta pornita („Asistența merge deja.”).
TIMP_ASTEAPTA_SERVER_S = 600
PAS_ASTEAPTA_SERVER_S = 10
PAS_ASTEAPTA_SERVER_MAX_S = 120
TEXT_ASTEAPTA_SERVER = N_("Serverul HD Satelit nu răspunde încă. Reîncerc singur, nu trebuie să faci nimic...")
NONCE_REFOLOSIT_S = 900
_nonceRatat = [None, 0]     # [nonce, ceasul monoton] al ultimei inregistrari ramase fara raspuns
_lacatNonce = threading.Lock()


def _noteazaNonce(ses, nonce, numai_daca=None):
	"""_nonceRatat: nonce ratat (refolosit de pornirea urmatoare) sau None (reusit / refuzat). O sesiune oprita intre timp
	(firul ei termina cererea dupa Opreste) nu mai schimba nimic peste pornirea noua. numai_daca: sterge numai acest numar."""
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


# Informarea, aceeasi pe televizor si in web: accesul echipei, protejarea conturilor, pastrarea datelor si oprirea.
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


# despre durata, pus dupa paragraful "Cât timp e pornită..." al informarii (in web si pe receptor): omul alege durata pe
# pagina de pornire (DURATE_MIN) si o schimba cat merge (schimbaDurata)
TEXT_DURATE = N_("Tu alegi cât timp e pornită, de la 2 ore până la permanent, și poți schimba durata cât merge. O "
	"oprești oricând, de pe receptor sau din pagina web. Până atunci, echipa poate intra oricând.")

# cine cere ajutor (din 0.6.21, _cine): pus dupa paragraful "Ce date ajung la noi..." al informarii, inaintea
# operatorului datelor (in web si pe receptor); aceleasi cuvinte despre amprenta ca nota testerilor (NOTA_SCURTA)
TEXT_CINE = N_("Ca să știm ce receptor cere ajutor, trimite și o amprentă calculată din placă, aceeași ca la "
	"programul de beta testeri (din ea nu se pot afla adresa MAC sau seria). Dacă ești beta tester, trimite și "
	"numele dat la înscriere sau, fără el, numele tău public.")

# Regula unica pentru pornire, informare si pagina web.
TEXT_CUM_MERGE = N_(
	"Echipa HD Satelit vede ecranele, setările și imaginea canalului și poate controla receptorul prin toate meniurile. "
	"Poți opri oricând.")


def textInformare():
	parti = _t(INFORMARE).split("\n\n")
	parti.insert(min(4, len(parti)), _t(TEXT_DURATE))
	# inaintea ultimului paragraf (operatorul datelor), deci dupa "Ce date ajung la noi..."
	parti.insert(max(len(parti) - 1, 0), _t(TEXT_CINE))
	return "\n\n".join(parti)


# Pagina de pornire (pe receptor si in web): numai randul scurt TEXT_SCURT, randul bifat dinainte TEXT_ACCEPT si Start.
# Termenii si conditiile intregi (textTermeni) se deschid la cerere: OK pe rand (receptor) sau legatura din fraza (web).
TEXT_SCURT = TEXT_CUM_MERGE
# banda de sus (si pagina web) cat echipa lucreaza: dupa ORICE cerere, nu numai dupa taste (orion_bilo, LinuxSat,
# 14.11.2026: a asteptat 20 de minute fara sa stie ca lucram, fiindca echipa numai citea)
TEXT_LUCREAZA = N_("HD Satelit lucrează acum pe receptorul tău")
# cat ramane banda "lucrează acum" dupa ultima cerere (secunde): echipa citeste un raspuns si trimite urmatoarea cerere
# in cateva minute; 3 minute acopera citirea fara sa ramana "lucrează" mult dupa ce echipa s-a oprit
LUCREAZA_S = 180
# dupa concluziile echipei (op "concluzii"), pana la alta cerere: omul afla ca am terminat si ce urmeaza; pe banda de
# un rand (centrata, fara rupere), deci nu mai lungi decat TEXT_BANDA_PANA / TEXT_BANDA_PERMANENT (altfel se taie
# capetele, adica tocmai calea spre oprire); propozitia intreaga e in fereastra concluziilor
TEXT_TERMINAT_PANA = N_("HD Satelit a terminat. Se oprește la %s")
TEXT_TERMINAT_PERMANENT = N_("HD Satelit a terminat. Oprește când vrei")
# in fereastra concluziilor, cat sesiunea merge inca (Rosu o opreste chiar de acolo) si dupa ce s-a oprit
TEXT_ROSU_OPRESTE = N_("Roșu: oprești asistența acum.")
TEXT_OPRITA_GATA = N_("Asistența s-a oprit. Nu mai ai nimic de făcut.")
# 0.7.8 (CR4, Eduard 18.11 17:25, asistenta 605562): omul care opreste asistenta primeste in mijlocul ecranului confirmarea,
# multumirea si concluziile de pana atunci (fereastra concluziilor, Screens/HdsAsistentaSemn); in web acelasi mesaj
TEXT_OPRITA_DE_OM = N_("Asistența s-a oprit la cererea ta. Mulțumim!")
TEXT_FARA_CONCLUZII = N_("Echipa nu a ajuns încă la concluzii.")
# anuntul de pe ecran cand sesiunea se opreste fara om (echipa a inchis-o sau a trecut timpul), dupa ce echipa a intrat
TEXT_SFARSIT_ECHIPA = N_("Echipa HD Satelit a terminat și a închis asistența. Nu mai ai nimic de făcut.")
TEXT_SFARSIT_TIMP = N_("Asistența s-a oprit singură: s-a terminat timpul ales. Nu mai ai nimic de făcut.")
# pe ecranul asistentei, sub "Pornită până la ...", cat e conectata si echipa nu lucreaza acum: opririle repezi cadeau in
# golul de dupa salut, cand ecranul arata numai jurnalul; fara promisiune de timp (echipa poate intra si dupa o ora),
# cu tasta care iese de pe ecran fara s-o opreasca (Rosu o opreste). Perechea din web: asistenta_web, "conectatNota"
TEXT_CONECTAT = N_("Echipa se uită imediat ce poate. Poți ieși cu EXIT, asistența rămâne pornită.")
TEXT_ACCEPT = N_("Accept termenii și condițiile")
TEXT_TERMENI = N_("Termenii și condițiile")
TEXT_FARA_BIFA = N_("Fără bifă, asistența nu pornește.")
TEXT_NIVEL = TEXT_CUM_MERGE
TEXT_ACORD = N_("Când apeși Start, confirmi că ești de acord cu aceste condiții și că ai cel puțin 16 ani sau "
	"acordul unui părinte.")


def textTermeni():
	"""Textul intreg al termenilor si conditiilor (fereastra derulanta de pe receptor si din web): informarea, nivelul
	si ce confirma Start (varsta)."""
	return "\n\n".join((textInformare(), _t(TEXT_ACORD)))


# "Cu ce te ajutam?": optional, pe ecranul de pornire si in pagina web. Cheia aleasa (lista inchisa, aceeasi ca pe
# server: unelte/asistenta/asistenta_lib.NEVOI) si un rand de text liber se trimit serverului odata cu inregistrarea
# si ajung in anuntul echipei; fara alegere si fara text, cererea e exact cea de dinainte. NEVOIE_NIMIC ("") e
# alegerea implicita: omul apasa Verde si porneste, fara pasi in plus.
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
# caracterele de control si de formatare (si cele care intorc sensul scrisului): nu pleaca la server
_FARA_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufff0-\ufffb"
	r"\ud800-\udfff]")


def alegeriNevoie():
	"""[(cheie, text tradus)] pentru ecranul de pornire si pentru pagina web; prima e "nimic anume" (implicita)."""
	return [(NEVOIE_NIMIC, _t(TEXT_NEVOIE_NIMIC))] + [(cheie, _t(text)) for cheie, text in NEVOI]


def curataNevoie(nevoie, detalii):
	"""(cheie, text) gata de trimis: o cheie din afara listei devine NEVOIE_NIMIC; textul: spatiile albe (si randurile
	noi) devin un spatiu, fara caractere de control sau de formatare, spatiile adunate, cel mult DETALII_MAX semne."""
	cheie = nevoie if isinstance(nevoie, str) and nevoie in dict(NEVOI) else NEVOIE_NIMIC
	if isinstance(detalii, bytes):
		detalii = detalii.decode("utf-8", "replace")
	text = detalii if isinstance(detalii, str) else ""
	text = "".join(" " if ch.isspace() else ch for ch in text[:DETALII_MAX * 4])
	text = " ".join(_FARA_CONTROL.sub("", text).split())[:DETALII_MAX].strip()
	return cheie, text


# duratele cu nume (restul in ore sau minute; 1440 = "24 de ore", cum o alege omul)
TEXTE_DURATE = {
	DURATA_PERMANENTA: N_("permanent"),
	10080: N_("o săptămână"),
	43200: N_("o lună"),
}
# orele de la 20 in sus (in romana "24 de ore"); msgid-ul "24 de ore" e luat de formatul ceasului (HdsAfisajDate)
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
	"""[(minute, text tradus)] pentru pagina de pornire, ecranul asistentei pornite si pagina web: numai DURATE_MIN,
	in ordine, 2 ore (implicita) intai."""
	return [(m, textDurata(m)) for m in DURATE_MIN]


# pana cand e pornita, pe ecranul asistentei si in web (TEXT_PORNITA_*) si in benzile de sus (TEXT_BANDA_*)
TEXT_PORNITA_PANA = N_("Pornită până la %s.")
TEXT_PORNITA_PERMANENT = N_("Pornită, fără sfârșit; o poți opri oricând.")
TEXT_BANDA_PANA = N_("Asistență de la distanță pornită până la %s")
TEXT_BANDA_PERMANENT = N_("Asistență de la distanță pornită, fără sfârșit")


def oraSfarsit(moment):
	"""Ziua si ora de sfarsit, scurt ("ZZ.LL, HH:MM"), in ora receptorului."""
	return time.strftime("%d.%m, %H:%M", time.localtime(moment))


def textPana(ses, banda=False):
	"""Pana cand e pornita sesiunea ses: "Pornită până la ZZ.LL, HH:MM." sau, la permanent, "Pornită, fără sfârșit;
	o poți opri oricând." (banda=True: textele benzii de sus)."""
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
	"""Calea de pe receptor spre ecran (pentru semnul de pe ecran si pentru pagina web), in limba receptorului: randul
	"Asistență de la distanță" din Setari, pentru oricine. scurt ramane pentru cine il da (calea e aceeasi)."""
	return " > ".join(_t(p) for p in ("Menu", "Settings", "Asistență de la distanță"))


# de ce s-a oprit o sesiune, pe intelesul omului (randul "oprită (...)" din jurnal); cheile sunt motivele din cod. Omul
# o opreste din trei locuri pe receptor (Rosu pe ecranul asistentei, Rosu in fereastra concluziilor, "Oprește asistența"
# la o parola): cheia spune locul (randul "oprita:" din jurnalul interfetei si POST inchide), textul ramane "de om"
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

# de unde a pornit o sesiune, pe intelesul omului (randul "pornită (...)" din jurnal); cheile sunt valorile de_la
ORIGINI = {
	"televizor": N_("de pe receptor"),
	"web": N_("din pagina web"),
}


def textMotiv(motiv):
	"""Motivul opririi pentru jurnal: textul lui tradus, altfel (eroare: ...) cuvantul "eroare" tradus si numele."""
	if motiv in MOTIVE_OPRIRE:
		return _t(MOTIVE_OPRIRE[motiv])
	# AST8: "de om (ecran): terminat" (de ce a oprit omul, pentru echipa): omul vede tot "de om"
	if motiv.split(": ", 1)[0] in MOTIVE_OPRIRE:
		return _t(MOTIVE_OPRIRE[motiv.split(": ", 1)[0]])
	if motiv.startswith("eroare: "):
		return "%s: %s" % (_t("eroare"), motiv[len("eroare: "):])
	return motiv


def sfatVpnEsec(motiv):
	"""RUA1312A: sfatul cu VPN dupa o pornire care n-a ajuns la server, pentru un receptor din Rusia sau cu meniul in rusa
	(Components/HdsAsistentaRusia); "" altfel. Nu arunca."""
	try:
		from Components import HdsAsistentaRusia as Rusia
		return Rusia.textVpn() if Rusia.pentruEsec(motiv) else ""
	except Exception as e:
		_jurnal("sfatul VPN: %r" % (e,))
		return ""


def textEroarePornire(motiv):
	"""Eroarea de pornire pentru ecran si web (ERORI_PORNIRE), cu sfatul cu VPN dedesubt cand e cazul."""
	text = _t(ERORI_PORNIRE.get(motiv, ""))
	vpn = sfatVpnEsec(motiv) if text else ""
	return "%s\n\n%s" % (text, vpn) if vpn else text


def _acum():
	"""Ceasul (monoton), inlocuit in probe."""
	return time.monotonic()


def _oraPerete():
	return time.time()


def disponibil():
	"""Functia merge numai daca verificarea semnaturii se poate face pe receptor: python3-cryptography sau, unde lipseste
	(GI S8120, SH4, fara Rust), libcrypto prin ctypes (HdsSemnatura.poateVerifica, cu vectorul RFC 8032; SPK0512C).
	Restul asistentei foloseste numai urllib si ssl din biblioteca standard."""
	if HdsSemnatura is None:
		return False
	try:
		return bool(HdsSemnatura.poateVerifica())
	except Exception:
		return False


# ---------------------------------------------------------------- cererea semnata

# Cel mai mare corp semnat primit (octetii canonici, dupa base64). Octetii sunt JSON numai ASCII: o litera greceasca,
# ruseasca sau araba ajunge \uXXXX (6 octeti), una din afara planului de baza (emoji) doua astfel de grupuri (12 octeti).
# Pana in 0.7.4 plafonul era 4096: concluziile de ~600 de litere ne-latine erau refuzate "forma", desi catalogul
# (data/asistenta/catalog.json, op concluzii) si unealta (CONCLUZII_MAX) primesc 2000 de semne (asistenta 289712,
# Vu+ Duo 4K SE, Grecia). 2000 x 12 plus antetul JSON incap in 32768. Unealta de pe PC (unelte/asistenta/asistenta_lib.py,
# cerere_max) stie plafonul fiecarei versiuni si opreste inainte de trimitere o cerere prea mare.
CERERE_MAX = 32768


def _stivaFir(fir, maxim=12):
	"""Stiva unui fir viu: "fisier:rand functie", cel mai adanc cadru intai (numai numele, fara variabile, ca
	HdsAsistentaPaza); [] cand firul s-a terminat."""
	cadru = sys._current_frames().get(getattr(fir, "ident", None))
	randuri = []
	while cadru is not None and len(randuri) < maxim:
		randuri.append("%s:%d %s" % (os.path.basename(cadru.f_code.co_filename), cadru.f_lineno, cadru.f_code.co_name))
		cadru = cadru.f_back
	return randuri


def termenCerere(op, args):
	"""Cate secunde asteapta bucla sesiunii cererea `op` (vezi TERMEN_CERERE_S)."""
	termen = TERMEN_CERERE_S
	if op in OPERATII_OPKG:
		termen = max(termen, getattr(Broker, "TERMEN_OPKG_S", 300) + TERMEN_CERERE_MARJA_S)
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
	"""Octetii canonici care se semneaza/verifica: JSON cu chei sortate, fara spatii, numai ASCII. Aceeasi functie e
	si in unealta de pe PC (unelte/asistenta/asistenta_lib.py); o proba verifica potrivirea octet cu octet. nonce (0.8.0):
	numarul intamplator al receptorului din sesiunea aceasta; gol la o sesiune pornita de o versiune mai veche."""
	obj = {"id": str(id_sesiune), "seq": int(seq), "op": str(op), "args": [str(a) for a in (args or [])]}
	if nonce:
		obj["n"] = str(nonce)
	return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def verificaCerere(exterior, id_sesiune, ultim_seq, chei=None, revocate=None, nonce=""):
	"""(bun, date, motiv): verifica o cerere transportata ({"c": base64(octeti), "s": textul .sig}). date e
	{"seq","op","args"} cand e buna si numai {"seq"} cand semnatura si sesiunea sunt bune, dar catalogul o refuza; altfel
	None. motiv (pentru jurnal) cand nu: forma, semnatura:<...>, alta-sesiune, alt-numar, seq-vechi, <motivul catalogului>.

	nonce (0.8.0): numarul intamplator ales de receptor la inregistrare si semnat de echipa in fiecare cerere. Id-ul
	sesiunii il alege serverul, deci numai cu id + seq un server care repeta un id putea da din nou cereri vechi, semnate
	pentru alta sesiune (semnalat de el bandido, LegitFTA 28717 post-110339). Gol = sesiune pornita de o versiune mai veche
	si reluata dupa actualizare: se primeste forma fara numar."""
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


# ---------------------------------------------------------------- stratul HTTP (inlocuit in probe)

def _internetMerge():
	"""False numai cand starea retelei (Components/HdsStareRetea: NTP proaspat sau un DNS public, fara serverul nostru) spune
	ca nu e internet; necunoscuta = True. Citeste numai memoria (nu porneste verificari, nu e pe firul enigma2)."""
	try:
		from Components import HdsStareRetea as R
		u = R._unic[0]
		return u is None or u.cod not in (R.FARA_ROUTER, R.FARA_INTERNET)
	except Exception:
		return True


def _motivRetea(eroare, dns_bun=False):
	"""Felul unei erori de retea. dns_bun (PZR0512A, forum 790 #6173, serverul asistentei blocat 05.12 16:43-17:45): adresa
	stb.hdsatelit.com s-a aflat chiar acum, deci un timp depasit sau o legatura rupta catre serverul nostru e „server”
	(problema la noi), nu „internet” (omul era trimis sa-si verifice internetul), afara de cazul cand starea retelei spune
	ca internetul lipseste."""
	import socket
	import ssl
	from urllib.error import URLError
	if isinstance(eroare, URLError):
		eroare = eroare.reason
	if isinstance(eroare, socket.gaierror):
		return "dns"
	if isinstance(eroare, ssl.SSLError):
		return "https"
	if (dns_bun or getattr(eroare, "_hds_adresa_cunoscuta", False)) and _internetMerge():
		return "server"
	return "internet"


def _inTermen(functie, secunde):
	# Rezolvarea DNS a sistemului poate astepta mult. Nu tine pornirea pe loc.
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
		return conexiune.getresponse().status
	finally:
		conexiune.close()


def _verificaPornire(server=SERVER):
	"""Motiv scurt sau sir gol: reteaua, DNS si HTTPS, inainte de inregistrare."""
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
		# ASF0612A: prin cererea DNS comuna (_adreseServer): un DNS agatat nu lasa la fiecare verificare (la 10 s) inca un
		# fir agatat in getaddrinfo, iar ultima adresa buna ajunge si aici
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
		# Un server care nu accepta HEAD raspunde 405; HTTPS tot a reusit.
		if cod in (401, 429):
			_jurnal("transport %s:443 HTTP %d" % (gazda, cod))
			return "refuz"
		return "server" if TransportRezerva.cod_cazut(cod) else ""
	except Exception as e:
		# DNS a mers: timpul depasit catre serverul nostru e la noi (PZR0512A)
		return _motivRetea(e, dns_bun=True)


def verificaPornire():
	def proba():
		# Un HEAD mic reusit nu confirma transferul unui JSON sau POST mare.
		return TransportRezerva.executa(SERVER, _verificaPornire,
			esec=lambda motiv: motiv in ('dns', 'https', 'server'), confirma=False)
	motiv = proba()
	# DNS/HTTPS pot opri pornirea chiar fara optiunea de asteptare internet.
	# A doua proba se face singura, inaintea acelui verdict.
	if motiv in ('dns', 'https', 'server') and TransportRezerva.adresa(SERVER) == SERVER:
		motiv = proba()
	return motiv


_ultimaEroareHttp = threading.local()

# ASF0612A (AS536, 06.12.2026, Novaler 4K PRO 0.8.0): asistenta a tacut 30 de minute, desi interfata si internetul
# mergeau (omul instala pluginuri). hds-blocaj-asistenta.txt arata firul sesiunii in socket.getaddrinfo (DNS-ul
# sistemului), chemat de urlopen prin http.client connect <- send. Termenul dat lui urlopen e al soclului: nu acopera
# DNS-ul, iar getaddrinfo-ul sistemului poate astepta oricat; firul nu si-a revenit pana cand interfata a fost oprita.
# De acum:
# - cererea merge pe firul ei (HdsAsistentaHttp); firul care a cerut (al sesiunii) asteapta cel mult termenul total
#   (timp + MARJA_HTTP_S + corpul trimis la VITEZA_MINIMA_OCTETI_S, ca un raspuns mare pe o legatura inceata sa nu
#   cada la nesfarsit), apoi inchide soclurile cererii (shutdown) si merge mai departe cu cod 0, ca la o retea cazuta;
#   cel mult FIRE_HTTP_AGATATE_MAX cereri ramase agatate, altfel nu porneste alta;
# - DNS-ul serverului se afla pe un singur fir comun (HdsAsistentaDns), asteptat cel mult TIMP_DNS_S; adresele aflate
#   se tin minte DNS_PROASPAT_S, iar cand DNS-ul nu raspunde sau da eroare se foloseste ultima adresa buna (la AS536
#   legatura catre server mergea, numai DNS-ul statea); o cerere DNS agatata nu inmulteste firele;
# - conexiunea o face asistenta (ca _httpsPornire): soclul cu termen pe adresa aflata, HTTPS cu numele serverului
#   (server_hostname) si contextul implicit al lui urllib, cererea si raspunsul prin http.client, redirectarile ca
#   urllib; termenul soclului ramane TIMP_CERERE_S pe fiecare pas (stagnare), plafonat de termenul total.
TIMP_DNS_S = 10
DNS_PROASPAT_S = 300
MARJA_HTTP_S = 10
VITEZA_MINIMA_OCTETI_S = 8192
FIRE_HTTP_AGATATE_MAX = 4
REDIRECTARI_MAX = 4
_lacatDns = threading.Lock()
_dnsTinut = {}           # (gazda, port) -> (ceasul monoton, adresele getaddrinfo)
_dnsInCurs = {}          # (gazda, port) -> cererea DNS care ruleaza acum (una singura)
_lacatHttp = threading.Lock()
_httpAgatate = [0]       # cereri abandonate dupa termen si inca vii
_httpInCurs = {}         # firul care a cerut (ident) -> ceasul monoton pana la care primeste sigur raspunsul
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
	"""Adresele lui gazda:port (forma getaddrinfo), asteptate cel mult termen secunde (si cel mult TIMP_DNS_S). Una
	singura cerere DNS ruleaza pentru o gazda; cand nu raspunde la timp sau da eroare, ultimele adrese bune (oricat de
	vechi). Fara adrese bune: eroarea DNS-ului sau socket.gaierror EAI_AGAIN."""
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
	"""Legatura n-a mers pe adresele tinute minte: urmatoarea cerere intreaba iar DNS-ul (adresele raman rezerva)."""
	with _lacatDns:
		tinut = _dnsTinut.get(cheie)
		if tinut is not None:
			_dnsTinut[cheie] = (time.monotonic() - DNS_PROASPAT_S - 1, tinut[1])


def _puneIntai(cheie, adresa):
	"""Adresa pe care a mers legatura trece prima in adresele tinute minte (urmatoarele cereri nu mai asteapta pe cele
	care nu raspund)."""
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


def _inchideSoclul(soclu):
	"""Trezeste firul care asteapta pe soclu (send, recv, connect): shutdown pe descriptor, fara close (il inchide firul
	lui). Pe un soclu deja inchis nu face nimic."""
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
			# TCP si TLS impart acelasi termen al adresei. Inca nu s-a trimis
			# nicio cerere: numai aici putem incerca adresa urmatoare pentru POST.
			ramas = _ramas(timp, pana)
			pana_adresa = time.monotonic() + ramas / (len(candidate) - index)
			brut = socket.socket(familie, tip, protocol)
			_gardaPune(garda, brut)
			brut.settimeout(_ramas(timp, pana_adresa))
			brut.connect(adresa)
			if context is not None:
				faza = "tls"
				brut.settimeout(_ramas(timp, pana_adresa))
				# Inregistram SSLSocket INAINTE de handshake, ca garda exterioara
				# sa-l poata inchide inclusiv cand negocierea ramane agatata.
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
		# acelasi context ca urlopen (fara context dat): verificarea pe care o avea si pana acum
		_contextHttps[0] = ssl._create_default_https_context()
	return _contextHttps[0]


def _proxy(schema):
	try:
		from urllib.request import getproxies
		return bool(getproxies().get(schema))
	except Exception:
		return False


def _prinUrllib(url, metoda, corp_octeti, h, timp):
	"""Calea veche (urlopen), numai cand mediul are proxy pentru schema adresei."""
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
		return e.code, corp


def _posteazaHttpDirect(url, metoda, corp_octeti, h, timp, pana, garda=None):
	"""O cerere HTTP(S), cu termenul soclului timp pe fiecare pas si niciun pas dupa pana (ceasul monoton). -> (cod, corp);
	codurile HTTP de eroare se intorc ca atare (ca HTTPError la urlopen); retea, DNS, HTTPS: exceptia."""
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
		conexiune = None
		try:
			if https:
				conexiune = http.client.HTTPSConnection(gazda, port, timeout=timp, context=_context())
			else:
				conexiune = http.client.HTTPConnection(gazda, port, timeout=timp)
			conexiune.sock = soclu
			cale = parti.path or "/"
			if parti.query:
				cale += "?" + parti.query
			antete = dict(h, Connection="close")
			soclu.settimeout(_ramas(timp, pana))
			conexiune.request(metoda, cale, body=corp_octeti, headers=antete)
			soclu.settimeout(_ramas(timp, pana))
			r = conexiune.getresponse()
			locatie = r.getheader("Location")
			if locatie and (r.status in (301, 302, 303, 307, 308) and metoda in ("GET", "HEAD")
					or r.status in (301, 302, 303) and metoda == "POST"):
				# ca urllib: POST redirectat cu 301/302/303 devine GET fara corp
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
			try:
				if conexiune is not None:
					conexiune.close()
				soclu.close()
			except Exception:
				pass
	raise OSError("prea multe redirectari")


def _posteazaHttp(url, metoda, corp_octeti, antete, timp=None):
	"""-> (cod HTTP, corp) sau (0, b"") fara retea; motivul in _ultimaEroareHttp.motiv, pe firul care a cerut. Firul care
	cere asteapta cel mult termenul total (ASF0612A, mai sus), oricat ar sta DNS-ul sau serverul."""
	timp = TIMP_CERERE_S if timp is None else timp
	h = {"User-Agent": "hdsatelit-receptor/1", "Accept": "application/json"}
	h.update(antete or {})
	_ultimaEroareHttp.motiv = ""
	total = timp + MARJA_HTTP_S + len(corp_octeti or b"") / float(VITEZA_MINIMA_OCTETI_S)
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
			# fara fir nou (memoria): cererea pe firul acesta, cu termenele soclului, ca pana acum
			lucru()
		terminat = garda["gata"].wait(total + 2)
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


# probele de pe PC pun aici functia lor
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
				return False  # Refuz al protocolului, inclusiv secretul sesiunii.
		except (ValueError, UnicodeError):
			pass
	return TransportRezerva.cod_cazut(cod)


# ---------------------------------------------------------------- modelul si versiunea

def _beta():
	"""Components.HdsBetaTester (modelul si versiunea, la fel ca programul de testeri), sau None fara el."""
	try:
		from Components import HdsBetaTester
		return HdsBetaTester
	except Exception:
		return None


def _model():
	"""Acelasi model ca in rapoartele pluginurilor, fara numele vechi din driver."""
	from Tools.HardwareInfo import getModelName
	model = getModelName()
	if model != "unknown":
		return model
	# Rezerva pentru o sesiune care stie deja modelul, dar nu are fisierele.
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
	"""Versiunea imaginii (ex. 0.6.10), aceeasi ca la programul de testeri; altfel randul version= din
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
	"""Numele public al testerului: cel dat de forum, altfel cel tinut in setari (ca betatester_web.numeForum)."""
	try:
		from Components import HdsForumReceptor
		nume = HdsForumReceptor.numePublic()
	except Exception:
		nume = ""
	return nume or b.public.value or ""


def _cine():
	"""Cine cere ajutor, cu datele programului de testeri (Components/HdsBetaTester.py), spuse in informare
	(TEXT_CINE): "amprenta" = amprenta receptorului (PBKDF2 din MAC si CID, din care acestea nu se pot afla; aceeasi
	ca in pachetele testerilor, unde primele 8 cifre sunt „Receptorul”); la un beta tester inscris (programul pornit, cu
	acordul pe nota de acum) si "tester" = primele 8 cifre ale identificatorului inscrierii („Înscrierea”; identificatorul
	intreg e cheia lui la serverul testerilor si nu pleaca) si "nume" = numele dat la inscriere sau, fara el, numele
	public. Ce nu se poate afla lipseste; fara nimic, corpul e cel de dinainte. Pe firul sesiunii (amprenta se calculeaza
	o data pe proces)."""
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


# ---------------------------------------------------------------- jurnalul sesiunii (in memorie + dosar temporar)

class Jurnal(object):
	"""Randurile sesiunii, cu ora locala, in memorie (vazute pe TV si in web) si oglindite intr-un fisier din dosarul
	temporar al sesiunii; totul se sterge la oprire."""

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


# ---------------------------------------------------------------- sesiunea si firul

class Sesiune(object):
	"""O sesiune de asistenta. Tine starea, codul, termenul, jurnalul si firul care intreaba serverul."""

	def __init__(self, nivel, durata_min, limba, server, de_la="televizor", versiune_text=VERSIUNE_TEXT, ctx=None,
			nevoie=NEVOIE_NIMIC, detalii=""):
		self.nivel = nivel if nivel in NIVELE else NIVEL_PORNIRE
		self.durata_min = int(durata_min) if int(durata_min) in DURATE_PRIMITE else DURATA_IMPLICITA_MIN
		# durata schimbata cat merge (schimbaDurata) si neajunsa inca la server: firul o trimite la inceputul fiecarei treceri
		# (_trimiteDurata) pana raspunde serverul; ramane si in fisierul de stare, deci si dupa o repornire
		self.durata_netrimisa = False
		self._durata_schimbari = 0         # cate schimbari: una venita cat pleca alta nu se pierde (_trimiteDurata)
		self.limba = (limba or "ro")[:8]
		self.server = server if server.endswith("/") else server + "/"
		self.de_la = de_la
		self.versiune_text = int(versiune_text)
		self.ctx = ctx or {}
		# "Cu ce te ajutam?": pleaca o singura data, la inregistrare (nu se tine in fisierul de stare)
		self.nevoie, self.detalii = curataNevoie(nevoie, detalii)
		self.cerere_inceput = None
		self.inceput_neterminat = None
		self._reincearca_pornire = False
		self._asteapta_internet = False
		self._asteapta_server = False        # PZR0512A: pornirea asteapta serverul nostru (TEXT_ASTEAPTA_SERVER)
		self._motiv_pornire = ""
		self.id = None
		self.secret = None
		self.cod = None
		self.stare = OPRIT
		self.motiv_oprire = ""
		self.ultim_seq = 0
		self.cerere_inceputa = None       # seq si op, salvate inaintea oricarei executii
		self.raspuns_netrimis = None      # raspunsul ramane pe disc pana il confirma serverul
		self._raspuns_salvat = None       # acelasi obiect, numai dupa salvare completa sau citire la reluare
		self._eroare_stare = None         # numai operatie/stadiu/errno/seq, nici continutul exceptiei
		self.nonce = ""                    # numarul intamplator al sesiunii (_inregistreaza), semnat in fiecare cerere
		self._refuzate = []                # amprentele cererilor refuzate fara semnatura buna (_face_cerere)
		self.pana_la_ora = None            # ora peretelui la care se opreste singura (None la permanent)
		self._ancora_ceas = None           # (ora peretelui, ceasul monoton) la ultima citire: _urmeazaCeasul
		# numai pentru socoteala ancorei (ramasS o cere si firul interfetei, la fiecare secunda): nu asteapta scrierea pe disc
		self._lacat_ceas = threading.Lock()
		self.copie_pentru = None           # id-ul sesiunii pentru care s-a incercat copia setarilor (_copia_inainte)
		self._fir_copie = None             # firul copiei setarilor (_porneste_copia), asteptat inaintea primei schimbari
		self._activ = _acum()              # ultima data cand s-a intamplat ceva (pornire, conectare, cerere)
		self._pornita_mono = _acum()       # pornirea (sau reluarea) acestei sesiuni, pentru randul opririi (_scrieOprirea)
		# 0.7.8 (ASL): reluarile dupa o iesire, o cadere sau o repornire ([{"cauza", "tacere_s"}], tinute in fisierul de
		# stare), semnul iesirii interfetei (laIesire) si timpul fara server (_urmeazaServerul), pentru randul opririi
		self.reluari = []
		self.iesire = None
		self._fara_server_din = None
		self._pauza_server_mono = None     # ultimul moment compensat al penei observate
		self.fara_server_s = 0
		self.pierderi_retea = 0
		self.dosar = None
		self.jurnal = None
		self._fir = None
		self._firCerere = None            # firul cererii care ruleaza acum (Sesiune._ruleazaCuTermen)
		# ASF0612A: firele sesiunii inlocuite de paza (_inlocuiesteFirul); cand se trezesc ies fara sa mai faca nimic
		self._fire_inlocuite = set()
		self._stop = threading.Event()
		self._lacat = threading.RLock()
		from Components.HdsAsistentaPaza import Paza
		self.paza = Paza(self)

	# -------- ajutoare de stare

	def permanenta(self):
		return self.durata_min == DURATA_PERMANENTA

	def ramasS(self):
		"""Secundele ramase pana la sfarsitul duratei alese; None la permanent."""
		if self.permanenta():
			return None
		if self.pana_la_ora is None:
			return self.durata_min * 60
		self._urmeazaCeasul()
		self._compenseazaLipsaServerului()
		return max(0, int(self.pana_la_ora - _oraPerete()))

	def _compenseazaLipsaServerului(self):
		"""Durata aleasa curge numai cat serverul raspunde. Fara I/O pe firul UI."""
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
		"""Ora de sfarsit (pana_la_ora, pe ceasul peretelui) se muta odata cu ceasul peretelui cand acesta sare (NTP, ora
		din transponder, ora HTTPS a serverului; receptoarele fara ceas hardware pornesc cu ore in urma): sesiunea tine cat
		a ales omul in timp scurs (ceasul monoton), nu se opreste cu "termen" la o corectura a ceasului si nu se lungeste
		la una inapoi. Afisajul ("Pornită până la ..."), fisierul de stare si reluarea dupa repornire folosesc mai departe
		pana_la_ora, deci raman potrivite cu ceasul corectat; fisierul de stare se scrie pe loc, ca o repornire venita
		inaintea cererii urmatoare sa nu gaseasca ora veche, trecuta dupa ceasul corectat. Mersul obisnuit al ceasului
		(sub SALT_CEAS_S intre doua citiri) nu muta nimic."""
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
		"""A trecut durata aleasa? (niciodata la permanent)"""
		return not self.permanenta() and self.ramasS() <= 0

	def activa(self):
		return self.stare in (VERIFICARE, INREGISTRARE, ASTEAPTA, CONECTAT)

	def _pas(self):
		"""Cat asteapta pana intreaba iar serverul: des cat e ceva de facut, rar dupa ACTIV_S fara nimic."""
		if _acum() - self._activ < ACTIV_S:
			return PAS_INTREBARE_S
		return max(PAS_INTREBARE_S, PAS_RAR_S)

	def _pune_stare(self, stare):
		self.stare = stare
		_anunta()

	# -------- durata schimbata cat merge (Verde "Schimbă durata" pe ecranul asistentei, lista din pagina web)

	def schimbaDurata(self, durata_min, de_la="televizor"):
		"""Durata noua, socotita de acum: ora de sfarsit (None la permanent) si ancora ceasului, apoi fisierul de stare si
		randul din jurnal (noul "Pornită până la ..."); serverul o afla de la fir (_trimiteDurata). Chemata de pe firul
		interfetei (ecranul asistentei, pagina web)."""
		with self._lacat_ceas:
			self.durata_min = durata_min
			self.pana_la_ora = None if self.permanenta() else _oraPerete() + durata_min * 60
			self._ancora_ceas = (_oraPerete(), _acum())
			if self._pauza_server_mono is not None:
				self._pauza_server_mono = _acum()
			self.durata_netrimisa = True
			self._durata_schimbari += 1
		# numai cat fisierul exista si sesiunea e activa: o oprire venita intre timp (_curata) nu se reinvie la pornire
		if self.id:
			self._scrie_stare(numai_daca_exista=True)
		if self.jurnal is not None:
			self.jurnal.adauga(textPana(self))
		_jurnal("durata schimbata (%s): %d minute%s" % (de_la, durata_min, "" if self.permanenta() else
			", raman %d s" % max(0, int(self.pana_la_ora - _oraPerete()))))
		_anunta()

	def _trimiteDurata(self):
		"""Durata schimbata ajunge la server (POST durata, cu secundele ramase pe ceasul receptorului), ca sa nu inchida
		sesiunea la ora de sfarsit de la pornire. O incearca la fiecare trecere a firului pana raspunde serverul; fara
		retea (cod 0, 5xx) incearca din nou. Un server fara cererea aceasta (404 "ruta") sau un refuz: un rand in jurnal si
		nu mai incearca."""
		if not self.durata_netrimisa or not self.id or not self.secret:
			return
		ramas = self.ramasS()
		versiune = self._durata_schimbari
		cod, o = _ceruta(self.server + "durata?id=" + self.id, "POST",
			{"durata_min": self.durata_min, "ramas_s": ramas}, {"X-Secret": self.secret})
		if cod == 0 or cod >= 500:
			return
		# o alta schimbare venita cat pleca aceasta ramane de trimis la trecerea urmatoare
		if versiune == self._durata_schimbari:
			self.durata_netrimisa = False
		if not (200 <= cod < 300):
			_jurnal("durata noua refuzata de serverul asistentei: %d %s" % (cod, o.get("eroare", "")))
		self._scrie_stare()

	# -------- pornire / oprire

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
				# Inca neinregistrata: numai dosarul propriu, niciodata starea unei sesiuni noi.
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
		# inainte ca starea sa iasa din cele active: banda (pe firul enigma2) vede oprirea si citeste imediat cum a fost
		_ultimaOprire[0] = {"id": self.id, "motiv": motiv, "cu_echipa": self.ultim_seq > 0}
		self._stop.set()
		self._pune_stare(SE_OPRESTE)

	def _scrieOprirea(self):
		"""Randul opririi in jurnalul interfetei (hds-interfata.log) si corpul lui POST inchide: motivul (de om (ecran),
		de om (web), termen, inchis, eroare: X ...), cate secunde a mers sesiunea (de la pornire sau de la reluare) si
		ultima cerere. Jurnalul sesiunii se sterge la oprire, iar serverul nu stia cine a pus "inchis": cinci sesiuni din
		15.11.2026 s-au inchis la 1-3 minute dupa salut si nu s-a putut afla daca le-a oprit omul sau firul."""
		# nimic de aici nu are voie sa opreasca curatarea (_curata sterge stare.json): la orice greseala, corpul gol
		try:
			# 0.7.8 (ASL): dupa o reluare, cauza ei si in motiv ("de om (ecran) (reluata: cadere a interfetei)"); serverul de
			# pana la 0.7.8 pastreaza din corp numai motiv, secunde si seq
			oprire = {"motiv": motivCuReluari(self.motiv_oprire, self.reluari),
				"secunde": max(0, int(_acum() - self._pornita_mono)), "seq": int(self.ultim_seq or 0)}
			if textInceputNeterminat(self):
				# Camp separat: motivul opririi are contract scurt ASCII pe server.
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
		# anunta serverul (cu motivul opririi, _scrieOprirea; serverul vechi ignora corpul) si sterge dosarul temporar
		# (cheia/jurnalul dispar)
		if self.id and self.secret:
			try:
				cod, _o = _ceruta(self.server + "inchide?id=" + self.id, "POST", oprire or {}, {"X-Secret": self.secret})
				# 0.7.8 (ASL): fara retea serverul nu afla oprirea (o vede numai tacuta); macar jurnalul o spune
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
			# sub lacat: semnul iesirii (laIesire) nu scrie fisierul inapoi dupa stergere (_scrie_stare cu numai_daca_exista)
			with self._lacat:
				for cale in (STARE_FISIER, STARE_FISIER + ".nou", STARE_FISIER + ".rezerva"):
					if os.path.exists(cale):
						os.remove(cale)
		except Exception:
			pass

	# -------- fisierul de stare (reluare dupa repornirea interfetei)

	def _scrie_stare(self, numai_daca_exista=False):
		with self._lacat:
			bun = self._scrie_stare_direct(numai_daca_exista)
			if not bun and (self._eroare_stare or {}).get('errno') == errno.ENOSPC:
				try:
					os.unlink(STARE_FISIER + '.rezerva')
				except OSError:
					return False
				self._rezerva_incercata = True
				# Aceeasi tranzactie durabila, verificata din nou inaintea brokerului.
				return self._scrie_stare_direct(numai_daca_exista)
			if bun and not getattr(self, '_rezerva_incercata', False):
				self._rezerva_incercata = True
				self._pregateste_rezerva_stare()
			return bun

	def _pregateste_rezerva_stare(self):
		"""Blocuri reale pentru urmatoarea salvare cand radacina se umple intre cereri."""
		cale = STARE_FISIER + '.rezerva'
		creat = False
		fd = None
		try:
			fd = os.open(cale, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
			creat = True
			f = os.fdopen(fd, 'wb')
			fd = None
			with f:
				f.write(b'\0' * 262144)
				f.flush()
				os.fsync(f.fileno())
			if os.name != 'nt':
				d = os.open(os.path.dirname(cale), os.O_RDONLY | os.O_DIRECTORY)
				try:
					os.fsync(d)
				finally:
					os.close(d)
		except FileExistsError:
			pass
		except OSError:
			if creat:
				try:
					os.unlink(cale)
				except OSError:
					pass
		finally:
			if fd is not None:
				os.close(fd)

	def _scrie_stare_direct(self, numai_daca_exista=False):
		# sub lacat: o scrie si firul interfetei, dupa un salt al ceasului (_urmeazaCeasul, rar) si la iesire (laIesire),
		# nu numai firul sesiunii. numai_daca_exista (laIesire): o sesiune activa care tocmai s-a oprit (_curata a sters
		# fisierul) nu se reinvie la pornirea urmatoare.
		with self._lacat:
			if self._stop.is_set() or not self.activa() or not self._firulMeu():
				return False
			self._compenseazaLipsaServerului()
			operatie, inlocuit = "verificare", False
			self._eroare_stare = None
			try:
				if numai_daca_exista and (not self.activa() or not os.path.exists(STARE_FISIER)):
					return False
				operatie = "mkdir"
				os.makedirs(os.path.dirname(STARE_FISIER), mode=0o700, exist_ok=True)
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
					# semn_iesire (0.7.8, ASL): scriitorul pune semnul iesirii (laIesire), deci lipsa lui "iesire" la
					# reluare inseamna cadere; un fisier fara cheie (scris de o versiune mai veche) da cauza necunoscuta
					operatie = "write"
					json.dump({"v": PROTOCOL, "id": self.id, "secret": self.secret, "server": self.server,
						"nivel": self.nivel, "durata_min": self.durata_min, "pana_la_ora": self.pana_la_ora,
						"ultim_seq": self.ultim_seq, "nonce": self.nonce, "limba": self.limba, "dosar": self.dosar,
						"cerere_inceputa": self.cerere_inceputa, "raspuns_netrimis": self.raspuns_netrimis,
						"cod": self.cod, "cerere_inceput": self.cerere_inceput, "inceput_neterminat": self.inceput_neterminat,
						"asteapta": self.stare == ASTEAPTA, "copie": self.copie_pentru,
						"semn_iesire": 1, "iesire": self.iesire, "reluari": self.reluari[-RELUARI_MAX:],
						"pauza_server_ora": _oraPerete() if self._pauza_server_mono is not None else None,
						"durata_netrimisa": bool(self.durata_netrimisa)}, f)
					operatie = "flush"
					f.flush()
					operatie = "fsync-fisier"
					os.fsync(f.fileno())
				except BaseException:
					# Inchiderea poate esua si ea; diagnosticul pastreaza eroarea initiala.
					try:
						f.close()
					except Exception:
						pass
					raise
				else:
					operatie = "close-fisier"
					f.close()
				# Opreste nu asteapta I/O sub lacat. Verificam din nou dupa scriere si inaintea executiei.
				if self._stop.is_set() or not self.activa() or not self._firulMeu():
					return False
				operatie = "replace"
				os.replace(nou, STARE_FISIER)
				inlocuit = True
				self._raspuns_salvat = None
				# Pe receptor trebuie sa ramana si schimbarea numelui dupa o repornire completa.
				if os.name != "nt":
					operatie = "open-director"
					dosar_fd = os.open(os.path.dirname(STARE_FISIER), os.O_RDONLY | os.O_DIRECTORY)
					try:
						operatie = "fsync-director"
						os.fsync(dosar_fd)
					finally:
						# Nu ascundem eroarea fsync cu o eventuala eroare secundara la close.
						if sys.exc_info()[0] is None:
							operatie = "close-director"
							os.close(dosar_fd)
						else:
							try:
								os.close(dosar_fd)
							except Exception:
								pass
				self._raspuns_salvat = self.raspuns_netrimis
				return True
			except Exception as e:
				# str(e), caile, id-ul sesiunii si starea pot contine date secrete. Numai valori finite, sigure.
				err = getattr(e, "errno", None)
				err = err if type(err) is int and 0 <= err <= 65535 else 0
				seq = self.ultim_seq if type(self.ultim_seq) is int and 0 <= self.ultim_seq < 2 ** 63 else 0
				stadiu = "dupa-inlocuire" if inlocuit else "inainte-inlocuire"
				self._eroare_stare = {"operatie": operatie, "stadiu": stadiu, "errno": err, "seq": seq}
				_jurnal("persistenta: operatie=%s stadiu=%s errno=%d seq=%d" % (operatie, stadiu, err, seq))
				return False

	# -------- firul

	def _firulMeu(self):
		"""False pe un fir al sesiunii inlocuit de paza (_inlocuiesteFirul): el nu mai intreaba, nu mai ruleaza cereri, nu
		opreste si nu curata sesiunea; le face firul nou."""
		return threading.current_thread() not in getattr(self, "_fire_inlocuite", ())

	def _ocupatRetea(self):
		"""Firul sesiunii e intr-o cerere HTTP care inca are termen (_posteazaHttp il intoarce sigur pana atunci)."""
		pana = _httpInCurs.get(getattr(self._fir, "ident", None))
		return pana is not None and time.monotonic() < pana

	def _inlocuiesteFirul(self, secunde):
		"""ASF0612A (AS536): paza (HdsAsistentaPaza.replace) vede firul sesiunii nemiscat de `secunde` in afara unei cereri
		a echipei si a unei cereri HTTP cu termen. Porneste alt fir pe aceeasi sesiune (acelasi id, secret, ultim_seq,
		fisier de stare: nimic nu se pierde, serverul nu afla nimic), iar cel vechi, cand se trezeste, iese fara efect
		(_firulMeu). Numai un rand in jurnalul interfetei, pentru echipa. -> True daca a pornit firul nou."""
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
		"""Firul pornit de _inlocuiesteFirul: bucla cererilor si, la sfarsit, oprirea ca in _ruleaza."""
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
			# ASF0612A: un fir inlocuit de paza nu curata sesiunea, care merge mai departe pe firul nou
			if self._firulMeu():
				self.jurnal.adauga(_t("oprită (%s)") % textMotiv(self.motiv_oprire) if self.motiv_oprire else _t("oprită"))
				# pentru anuntul de sfarsit (textSfarsit): cum s-a oprit si daca echipa a intrat (a trimis macar o cerere)
				_ultimaOprire[0] = {"id": self.id, "motiv": self.motiv_oprire, "cu_echipa": self.ultim_seq > 0}
				self._pune_stare(OPRIT)
				self._curata(self._scrieOprirea())
				_uita(self)

	def _pornesteCuInternet(self):
		termen = _acum() + (TIMP_ASTEAPTA_INTERNET_S if asteaptaInternet() else 0)
		# PZR0512A: serverul nostru care nu raspunde are asteptarea lui, si fara optiunea de internet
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
					# serverul a raspuns, dar acum lipseste internetul: asteptarea internetului se socoteste de acum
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
		"""RUA1312A: in Rusia unii furnizori limiteaza legatura cu serverul nostru: sfatul cu VPN in jurnal, o data pe
		sesiune (la prima asteptare sau la pornirea cazuta)."""
		if getattr(self, "_vpn_spus", False):
			return
		vpn = sfatVpnEsec(motiv)
		if vpn:
			self._vpn_spus = True
			self.jurnal.adauga(vpn)

	def _inregistreaza(self):
		# numarul intamplator al acestei sesiuni: fiecare cerere a echipei il are in octetii semnati (verificaCerere).
		# PZR0512A: acelasi la reincercari si la o apasare noua dupa o inregistrare ratata (NONCE_REFOLOSIT_S), ca serverul
		# sa poata da aceeasi sesiune in loc de una noua: cat serverul a fost blocat (05.12 16:43-17:45), un receptor a
		# lasat 22 de sesiuni pe server, fiecare cu alt numar
		if not self.nonce:
			with _lacatNonce:
				vechi, cand = _nonceRatat
			self.nonce = vechi if vechi and 0 <= _acum() - cand <= NONCE_REFOLOSIT_S else os.urandom(16).hex()
		corp = {"v": PROTOCOL, "model": _model(), "imagine": _versiuneImagine(), "nivel": self.nivel,
			"durata_min": self.durata_min, "limba": self.limba, "nonce": self.nonce}
		# cine cere ajutor (amprenta; la un beta tester si inscrierea si numele), ca echipa sa stie al cui e receptorul
		corp.update(_cine())
		# campurile optionale numai cand omul a spus ceva: altfel corpul e cel de dinainte
		if self.nevoie:
			corp["nevoie"] = self.nevoie
		if self.detalii:
			corp["detalii"] = self.detalii
		cod, o = _ceruta(self.server + "inregistreaza", "POST", corp, {})
		if cod == 0 or cod >= 500 or cod == 404 or (cod == 403 and not o.get('eroare')):
			motiv = getattr(_ultimaEroareHttp, "motiv", "") if cod == 0 else "server"
			if motiv in ("", "internet") and _internetMerge():
				# verificarea de pornire (DNS si HTTPS) a trecut chiar acum: timpul depasit e la serverul nostru (PZR0512A)
				motiv = "server"
			_noteazaNonce(self, self.nonce)
			self._esecPornire(motiv or "internet")
			return False
		if not (200 <= cod < 300) or not o.get("id") or not o.get("secret") or not o.get("cod"):
			# refuzat: numarul nu se mai refoloseste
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
		# Serverul limiteaza asteptarea; o sesiune stearsa nu se poate relua.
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
		"""O data pe sesiune, cand echipa a intrat, inaintea primei cereri: copia setarilor (faCopieAsistenta), pentru
		„Pune înapoi cum era”. Numai la nivelul B (A nu schimba nimic) si numai cu ctx-ul receptorului
		(Screens/HdsAsistentaSemn.ctxReceptor), care da ctx["setari_acum"]: settings de acum (config.pickle() pe firul
		enigma2); daca el nu raspunde la timp (None), fa_copia ia fisierul de pe disc. O sesiune reluata cu acelasi id
		(fisierul de stare, "copie") nu o mai face; copie_pentru se scrie dupa incercare, reusita sau nu, inaintea
		primei cereri: dupa ce echipa a schimbat ceva, o copie noua n-ar mai fi „cum era”. O copie ratata e numai un
		rand in jurnal; sesiunea merge mai departe."""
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
			# Albastru "Pune înapoi cum era" numai dupa prima schimbare a echipei (SEMN_FARA_SCHIMBARI)
			ok, motiv = faCopieAsistenta(text, fara_schimbari=True)
		except Exception as e:
			ok, motiv = False, type(e).__name__
		self.copie_pentru = self.id
		if getattr(self, "_copie_depasita", False):
			# o cerere de control a mers inainte de sfarsitul copiei (_asteapta_copia): semnul scris de faCopieAsistenta
			# ar ascunde Albastru, desi echipa a schimbat deja ceva
			_scoateSemnul()
		if self._stop.is_set():
			# ASI7: copia ruleaza pe firul ei si poate termina dupa Opreste; fisierul de stare sters de _curata nu se
			# scrie din nou (sesiunea s-ar relua la pornirea urmatoare) si nici jurnalul sesiunii oprite
			return
		self._scrie_stare(numai_daca_exista=True)
		if ok:
			self.jurnal.adauga(_t(TEXT_COPIE_FACUTA))
		else:
			self.jurnal.adauga(_t(TEXT_COPIE_RATATA) % motiv)

	def _porneste_copia(self):
		"""Copia setarilor pe firul ei (ASI7, 22.11.2026, asistenta 190608: pe firul cererilor tinea 4-5 minute fara nicio
		cerere, stick cu 25 de sloturi montate). Citirile echipei pleaca indata; prima cerere care schimba ceva o asteapta
		(_asteapta_copia), deci copia ramane "cum era". O data pe sesiune, ca _copia_inainte."""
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
		"""Inaintea primei cereri de control (cele care schimba ceva pe receptor): copia setarilor sa fie gata. -> False
		dupa Opreste (cererea nu se mai face), altfel True."""
		fir = getattr(self, "_fir_copie", None)
		if fir is not None and fir.is_alive():
			self.jurnal.adauga(_t(TEXT_ASTEAPTA_COPIA))
			# cel mult TERMEN_COPIE_S: pe un receptor cu multe pluginuri si / aproape plin prima cerere de control a
			# asteptat copia 9 minute, fara niciun raspuns spre echipa (asistenta 533827, 25.11.2026); dupa termen
			# cererea merge, iar copia se termina singura pe firul ei (fisierele citite dupa pot prinde prima schimbare)
			sfarsit = time.time() + TERMEN_COPIE_S
			while fir.is_alive() and not self._stop.is_set() and time.time() < sfarsit:
				fir.join(1)
			if fir.is_alive() and not self._stop.is_set():
				self._copie_depasita = True
				_jurnal("copia setarilor nu e gata dupa %d s: prima schimbare a echipei merge inainte" % TERMEN_COPIE_S)
		return not self._stop.is_set()

	def _bucla_cereri(self):
		self.paza.start()
		# copia setarilor pe firul ei (si la o sesiune reluata dupa repornire, daca n-a fost incercata); citirile nu o
		# asteapta, prima schimbare da (_face_cerere)
		try:
			self._porneste_copia()
		except Exception as e:
			_jurnal("copia setarilor: %s" % type(e).__name__)
		# ASF0612A: dupa fiecare pas care poate astepta, un fir inlocuit de paza (_inlocuiesteFirul) iese fara efect, iar
		# firul bun bate (paza.bataie), ca paza sa vada ca nu sta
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
			cod, o = _ceruta(url, "GET", None, {"X-Secret": self.secret})
			if not self._firulMeu():
				return
			self.paza.poll(cod)
			self._urmeazaServerul(cod, inceput)
			stare = self._stareServer(cod, o)
			if stare in ("inchis", "expirat", "respins"):
				self.opreste(stare)
				return
			for exterior in (o.get("cereri") or [])[:20]:
				if self._stop.is_set() or not self._firulMeu():
					break
				self._face_cerere(exterior)
				self._activ = _acum()
				self.paza.bataie()
			self._asteapta_pas(self._pas())

	def _face_cerere(self, exterior):
		if self._stop.is_set():
			return
		# Rezultatul cererii precedente ajunge la echipa inaintea altei executii.
		if getattr(self, "raspuns_netrimis", None) is not None and not self._livreaza_raspuns():
			return
		if not self._firulMeu():
			return
		bun, date, motiv = verificaCerere(exterior, self.id, self.ultim_seq, nonce=self.nonce)
		if not bun:
			amprenta = _amprentaCerere(exterior)
			if amprenta in self._refuzate:
				# refuzata deja, fara semnatura buna: serverul o da la fiecare intrebare (seq > ultim_seq), dar are o
				# singura data rand in jurnal si un singur raspuns
				return
			self.jurnal.adauga(_t("cerere refuzată: %s") % motiv)
			# ultim_seq se muta numai cand semnatura si sesiunea sunt bune (date = {"seq"}: a refuzat-o catalogul). Pana in
			# 0.7.9 se muta si dupa un seq NEVERIFICAT: un server putea trimite o cerere falsa cu seq foarte mare, iar toate
			# cererile adevarate de dupa ea erau refuzate "seq-vechi" (el bandido, LegitFTA 28717 post-110339).
			seq = _seq_din(exterior)
			if seq is not None and seq > self.ultim_seq:
				# si echipa afla ca a fost refuzata (altfel ar astepta un raspuns care nu vine niciodata): un raspuns scurt
				# cu motivul, numai pentru un seq nou (o cerere reluata nu primeste nimic)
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
			# omul vede ce taste apasa echipa
			eticheta = "%s: %s" % (eticheta, args[0])
		elif op == "text" and args:
			eticheta = "%s: %s" % (eticheta, _t("%d semne") % len(args[0]))
		elif op == "citeste" and args:
			# omul vede ce fisier sau dosar citeste echipa
			eticheta = "%s: %s" % (eticheta, args[0])
		if op in ("citeste", "jurnal") and len(args) > (1 if op == "citeste" else 2) and args[-1]:
			# "de la octetul": si omul vede de unde
			eticheta = "%s %s" % (eticheta, _t("(de la octetul %s)") % args[-1])
		if op == "mesaj" and args and isinstance(args[0], str) and args[0].strip():
			# mesajul intreg, ca pe televizor: omul il reciteste aici si in web (pe ecran sta pana la prima lui tasta);
			# banda paginilor web il arata si ea (ultimulMesaj)
			text = " ".join(args[0].split())
			# MSG1412A: din 0.8.2 mesajul are si randuri (pana la 2000 de semne); banda web le pastreaza, jurnalul ramane pe
			# un rand
			_ultimulMesaj[0] = {"id": self.id, "text": curataConcluzii(args[0]) or text, "ora": _oraPerete()}
			self.jurnal.adauga("%s %s" % (_t("Mesaj de la HD Satelit:"), text))
		else:
			self.jurnal.adauga("%s: %s" % (fel, eticheta))
		if fel_cat not in ("citire", "proba") and not self._asteapta_copia():
			# copia setarilor (pe firul ei) gata inaintea primei schimbari: "Pune inapoi cum era" ramane cum era (ASI7);
			# citirile si probele (mesaj, intrebare, captura, concluzii: nu schimba nimic) nu o asteapta. Dupa Opreste
			# cererea nu se mai face.
			return
		if not self._firulMeu():
			# ASF0612A: firul a fost inlocuit cat astepta copia; cererea o face firul nou (acelasi seq), nu de doua ori
			return
		if fel_cat == "control":
			# prima schimbare a echipei: de acum "Pune inapoi cum era" are rost; inainte de rulare, fiindca o repornire
			# a interfetei (reporneste, taste, o setare) poate veni inaintea raspunsului
			_scoateSemnul()
		# orice cerere (si citirile): banda spune ca echipa lucreaza
		_ultimControl[0] = _acum()
		# Orice operatie poate fi intrerupta. Numarul si semnul executiei se scriu impreuna,
		# inainte de broker, inclusiv pentru citiri si probe. Nu pastram argumentele cererii.
		with self._lacat:
			# ASF0612A: luarea cererii sub lacat. Doua fire (unul inlocuit de paza cat statea in fsync si cel nou, sau doua
			# inlocuitoare) pot trece de verificarile de mai sus cu acelasi seq; numai primul care ia lacatul o face.
			if not self._firulMeu() or seq <= self.ultim_seq:
				return
			self.cerere_inceputa = {"seq": seq, "op": op}
			self.ultim_seq = seq
			salvata = self._scrie_stare()
		if salvata is False:
			eroare = self._eroare_stare
			text = _t("Cererea %d nu a fost executată: starea nu s-a putut salva. Trimite o cerere nouă pentru reîncercare.") % seq
			if eroare is not None:
				text += " (operatie=%s stadiu=%s errno=%d)" % (eroare["operatie"], eroare["stadiu"], eroare["errno"])
			self._trimite_raspuns(seq, op, Broker.Rezultat(1,
				text=text))
			return
		if self._stop.is_set() or not self.activa() or not self._firulMeu():
			return
		_anunta()
		# stop: op "intrebare" asteapta raspunsul omului si iese indata ce asistenta se opreste (asteaptaRaspuns)
		self.paza.operation = op
		try:
			rez = self._ruleazaCuTermen(seq, op, args)
		finally:
			self.paza.operation = ""
			# dupa o cerere lunga (pana la termenul ei) paza nu socoteste timpul cererii ca fir nemiscat
			self.paza.bataie()
		_ultimControl[0] = _acum()
		if op == "concluzii":
			# echipa a trimis concluziile: a terminat, pana la o alta cerere
			if rez.cod_iesire == 0:
				_terminat[0] = self.id
		elif op != "mesaj":
			_terminat[0] = None
		self.jurnal.adauga(_t("    răspuns: cod %d, %d octeți") % (rez.cod_iesire, rez.marime()))
		self._trimite_raspuns(seq, op, rez)

	def _ruleazaCuTermen(self, seq, op, args):
		"""Broker.ruleaza pe un fir al cererii, asteptat cel mult termenCerere(op, args) secunde. Dupa termen: un raspuns
		"(timp depasit ...)" pentru echipa, un rand in jurnalul omului, iar bucla merge mai departe; cererea agatata isi
		termina treaba pe firul ei, iar raspunsul ei tarziu se arunca (serverul are deja unul pentru seq)."""
		ctx = dict(self.ctx, nivel=self.nivel, stop=self._stop)
		gata = threading.Event()
		stare = {}
		termen = termenCerere(op, args)
		cerere = ({"sesiune": self, "q": None, "pana": _acum() + termen,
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
				if stare.get("abandonata"):
					_jurnal("cererea %s (%s) a terminat dupa termen; raspunsul ei nu mai pleaca" % (seq, op))

		fir = threading.Thread(target=lucru, name="HdsAsistentaCerere")
		fir.daemon = True
		# diagnosticul de blocaj (HdsAsistentaPaza) arata si stiva acestui fir, nu numai a firului sesiunii care asteapta
		self._firCerere = fir
		fir.start()
		try:
			if not (_asteaptaCerereaIntrebare(gata, cerere) if cerere is not None else gata.wait(termen)):
				stare["abandonata"] = True
				if not gata.is_set():
					stiva = _stivaFir(fir)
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
		return stare.get("rez")

	def _contactInAsteptare(self):
		"""Contact fara preluarea altei cereri. Numai firul sesiunii care asteapta dialogul.
		Ruta existenta de stare atinge contactul serverului; nu confirma desenul GUI."""
		def vie():
			return _sesiune is self and not self._stop.is_set() and self.activa() \
				and not self.expirata() and self._firulMeu()
		if not vie():
			return
		try:
			cod, raspuns = _ceruta(self.server + "stare?id=" + self.id, "GET", None, {"X-Secret": self.secret})
		except Exception:
			# Un contact auxiliar esuat nu inlocuieste raspunsul dialogului.
			cod, raspuns = 0, {}
		if not vie():
			return
		self.paza.poll(cod)
		self._urmeazaServerul(cod)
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
			# Refuzurile de protocol nu sunt executii incepute si nu opresc cererile bune.
			self._ceruta_raspuns(corp)

	def _corp_raspuns(self, seq, op, rez):
		if rez.octeti is not None:
			date = rez.octeti
			tip = rez.tip
		else:
			date = (rez.text or "").encode("utf-8", "replace")
			tip = "text"
		gz = base64.b64encode(gzip.compress(date)).decode("ascii")
		return {"v": PROTOCOL, "seq": seq, "op": op, "cod_iesire": rez.cod_iesire, "tip": tip,
			"marime": len(date), "raspuns_gz": gz}

	def _pastreaza_raspuns(self, corp):
		with self._lacat:
			self.raspuns_netrimis = corp
			self.cerere_inceputa = None
			return self._scrie_stare()

	def _livreaza_raspuns(self):
		corp = self.raspuns_netrimis
		if corp is None:
			return True
		# Un rezultat deja durabil poate pleca si cand o rescriere identica ar esua (de exemplu ENOSPC).
		# Daca nu a fost salvat, ramane in RAM si nu pleaca pana la salvarea completa, ca pana acum.
		if self._stop.is_set() or not self._firulMeu() or (self._raspuns_salvat is not corp and not self._scrie_stare()):
			return False
		if not self._ceruta_raspuns(corp):
			return False
		with self._lacat:
			if self._stop.is_set() or not self._firulMeu():
				return False
			# Un ACK intarziat al aceluiasi rezultat nu sterge rezultatul cererii urmatoare.
			if self.raspuns_netrimis is not corp:
				return self.raspuns_netrimis is None
			self.raspuns_netrimis = None
			if not self._scrie_stare():
				self.raspuns_netrimis = corp
				return False
		return True

	def _ceruta_raspuns(self, corp):
		if self._stop.is_set():
			return False
		try:
			cod, o = _ceruta(self.server + "raspuns?id=" + self.id, "POST", corp, {"X-Secret": self.secret})
			# Reteaua poate cadea dupa ce serverul a pastrat deja raspunsul.
			return (200 <= cod < 300) or (cod == 409 and o.get("eroare") == "deja")
		except Exception as e:
			_jurnal("raspuns: %s" % type(e).__name__)
			return False

	def _asteapta_pas(self, s):
		self._stop.wait(s)

	def _stareServer(self, cod, raspuns):
		# Numai erorile explicite ale protocolului inchid sesiunea disparuta.
		if (cod == 403 and raspuns.get("eroare") == "secret") or \
			(cod == 404 and raspuns.get("eroare") == "necunoscut"):
			return "expirat"
		return raspuns.get("stare") if 200 <= cod < 300 else None

	def _urmeazaServerul(self, cod, inceput=None):
		"""0.7.8 (ASL): cat serverul nu raspunde (fara retea, DNS, HTTPS sau server cazut: cod 0 sau 5xx), sesiunea ramane
		pornita si intreaba mai departe, dar echipa o vede tacuta. Un rand in jurnalul interfetei la inceputul pierderii (cu
		felul ei) si unul la revenire (cu durata), nu la fiecare intrebare; totalul pleaca la oprire (_scrieOprirea). Nu
		arunca (e pe drumul intrebarilor)."""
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
					fel = (getattr(_ultimaEroareHttp, "motiv", "") or "internet") if cod == 0 else "server %d" % cod
					_jurnal("reteaua: serverul asistentei nu raspunde (%s); sesiunea ramane pornita si incearca mai departe"
						% fel)
			elif self._fara_server_din is not None:
				durata = max(0, int(_acum() - self._fara_server_din))
				self._fara_server_din = None
				self._pauza_server_mono = None
				self.fara_server_s += durata
				_jurnal("reteaua: serverul asistentei raspunde din nou, dupa %d s" % durata)
			if self.id and (avea_pana or cod == 0 or cod >= 500):
				self._scrie_stare(numai_daca_exista=True)
		except Exception:
			pass


# cand a rulat ultima cerere (ceasul monoton; orice op, din 0.7.5, nu numai cele de control): banda de sus arata
# TEXT_LUCREAZA cat timp e proaspata
_ultimControl = [None]
# id-ul sesiunii in care echipa a trimis concluziile si n-a mai cerut altceva dupa ele (None: nu a terminat)
_terminat = [None]
# cum s-a oprit ultima sesiune: {"id", "motiv", "cu_echipa"} (textSfarsit)
_ultimaOprire = [None]


def terminatAcum(ses=None):
	"""True cand echipa a trimis concluziile in sesiunea activa si n-a mai cerut nimic dupa ele."""
	ses = ses if ses is not None else _sesiune
	return ses is not None and ses.activa() and bool(getattr(ses, "id", None)) and _terminat[0] == ses.id


def lucreazaAcum():
	"""True cat echipa lucreaza pe receptor (o cerere in ultimele LUCREAZA_S secunde), dar nu dupa concluzii."""
	t = _ultimControl[0]
	return t is not None and _acum() - t < LUCREAZA_S and not terminatAcum()


def textActivitate(ses=None):
	"""Ce face echipa acum, pentru banda de sus si pagina web: "HD Satelit a terminat..." dupa concluzii, "HD Satelit
	lucrează acum..." cat cererile sunt proaspete, altfel "" (banda arata atunci pana cand e pornita)."""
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
	"""Randul de sub "Pornită până la ..." pe ecranul asistentei, cat sesiunea e conectata: ce face echipa
	(textActivitate: "lucrează acum" / "a terminat...") sau, cand nu lucreaza acum, TEXT_CONECTAT; "" in alte stari."""
	ses = ses if ses is not None else _sesiune
	if ses is None or ses.stare != CONECTAT:
		return ""
	return textActivitate(ses) or _t(TEXT_CONECTAT)


def textSfarsit(id_sesiune):
	"""Anuntul de pe ecran la sfarsitul sesiunii id_sesiune, cand s-a oprit fara om (echipa a inchis-o, a trecut timpul)
	si echipa intrase; altfel "" (omul care o opreste stie, iar o sesiune fara echipa nu are ce anunta)."""
	o = _ultimaOprire[0]
	if not o or not id_sesiune or o.get("id") != id_sesiune or not o.get("cu_echipa"):
		return ""
	if o.get("motiv") == "inchis":
		return _t(TEXT_SFARSIT_ECHIPA)
	if o.get("motiv") in ("termen", "expirat"):
		return _t(TEXT_SFARSIT_TIMP)
	return ""


# ---------------------------------------------------------------- intrebarea echipei (op "intrebare")
# 0.7.7 (asistenta 755708, Vu+ Solo SE, TODO 16.11 01:10): op "mesaj" e numai intr-o parte, iar un om a dat acordul pentru
# o instalare ocolit, prin Beta tester > Trimite mesaj. Op "intrebare" deschide pe televizor (Screens/HdsAsistentaSemn, o
# fereastra MessageBox) si in pagina web a asistentei aceeasi intrebare, cu Nu / Da sau cu 2-4 variante scurte ale echipei.
# Firul sesiunii asteapta raspunsul omului (asteaptaRaspuns, cel mult INTREBARE_MAX_S) si il trimite echipei ca raspuns al
# acelei cereri: serverul ramane cel de acum (un raspuns pe cerere). O singura intrebare deodata; primul raspuns, de pe
# televizor sau din web, o inchide peste tot. Timpul trecut, EXIT, oprirea asistentei sau o fereastra care nu s-a putut
# deschide nu sunt niciodata un raspuns: textul pentru echipa spune care a fost (textRaspunsIntrebare).
INTREBARE_IMPLICIT_S = 180
INTREBARE_MIN_S = 30
INTREBARE_MAX_S = 300
# Buget tehnic separat de timpul omului; include coada, deschiderea si predarea navigatorului.
INTREBARE_AFISARE_S = 300
INTREBARE_CONTACT_S = 20
INTREBARE_VARIANTE_MAX = 4
INTREBARE_VARIANTA_SEMNE = 40
# fara variante: Nu (ales, primul) si Da, ca ferestrele Da/Nu ale imaginii cu "Nu" ales; echipa primeste "Nu" / "Da"
INTREBARE_DA_NU = (("Nu", N_("No")), ("Da", N_("Yes")))
TEXT_INTREBARE_TITLU = N_("Întrebare de la HD Satelit")
TEXT_INTREBARE_INCHISA = N_("Întrebarea s-a închis între timp.")
# 0.7.8 (RSP): omul poate raspunde si cu un text scurt scris de el. Echipa il cere cu "*" in
# variante: "*" singur = numai raspunsul scris; "Da|Nu|*" = variantele si randul "Scrie răspunsul" (ultimul; cu "*", 0-3
# variante). Pe televizor ramane fereastra intrebarii (intrebarea se vede intreaga, la "*" singur randul e deja ales), iar
# randul deschide tastatura de pe ecran; in pagina web un camp si "Trimite". Cat scrie omul,
# cronometrul sta oprit pana la o pauza de INTREBARE_SCRIS_PAUZA_S fara taste. Dupa anulare raman cel putin
# INTREBARE_SCRIS_S. Raspunsul: un rand, cel mult
# INTREBARE_SCRIS_SEMNE semne, trimis echipei ca "raspuns scris: ..." (trece prin filtrul secretelor brokerului).
INTREBARE_SCRIS = "*"
INTREBARE_SCRIS_S = 120
INTREBARE_SCRIS_PAUZA_S = 120
INTREBARE_SCRIS_IMPLICIT_S = 300
INTREBARE_SCRIS_SEMNE = 200
TEXT_INTREBARE_SCRIE = N_("Scrie răspunsul")
# MSG1412A (14.12.2026, asistenta AS1031): din 0.8.2 textul intrebarii (si al mesajului) are pana la 2000 de semne, cu
# randuri, intr-o fereastra care se deruleaza (Screens/HdsAsistentaSemn.HdsIntrebareEchipa). O intrebare mai lunga decat
# INTREBARE_TEXT_SCURT primeste timp de citit in plus (secundeCitire): 2000 de semne = 120 s.
INTREBARE_TEXT_SCURT = 200
INTREBARE_CITIRE_SEMNE = 15
INTREBARE_CITIRE_MAX_S = 120


class Intrebare(object):
	"""O intrebare a echipei: textul, variantele (chei: ce primeste echipa; etichete: ce vede omul), termenul si
	raspunsul (indicele variantei sau, cu scris, textul omului: raspunsScris), sau de ce n-a venit (fara: termen, exit,
	oprita, inlocuita, standby, nearatata)."""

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
		# tastatura raspunsului deschisa acum pe televizor (incepeScrisul / gataScrisul) si termenul mutat pentru ea
		self.scria = False
		self.tastatura_deschisa = False
		self.ramas_scris = None
		self.ultima_tasta_scris = None
		self.prelungita = False
		self.gata = threading.Event()

	def ramasS(self):
		if self.asteapta_afisarea:
			return self.secunde if _acum() < self.pana_afisare else 0
		ramas, ultima = self.ramas_scris, self.ultima_tasta_scris
		if self.scria and ramas is not None and ultima is not None:
			# Tastatura TV ramane deschisa pana la confirmare sau anulare.
			if self.tastatura_deschisa:
				return max(0, int(round(ramas)))
			pauza = max(0, _acum() - ultima - INTREBARE_SCRIS_PAUZA_S)
			return max(0, int(round(ramas - pauza)))
		ramas = self.pana - _acum()
		if self.afisata_la is not None:
			# Dupa afisare nu taiem ultima fractiune din timpul de raspuns.
			import math
			return max(0, int(math.ceil(ramas)))
		return max(0, int(round(ramas)))

	def public(self):
		# eticheta_scris (AST8): randul scris al intrebarii de inceput ("Altceva, scriu eu"); "" = cea obisnuita
		return {"id": self.id, "text": self.text, "variante": list(self.etichete), "ramas_s": self.ramasS(),
			"scris": self.scris, "eticheta_scris": getattr(self, "eticheta_scris", "") or "",
			"text_initial": getattr(self, "ciorna_inceput", ""),
			"asteapta_afisarea": self.asteapta_afisarea,
			"motiv_asteptare": textAsteptareIntrebare(self) if self.asteapta_afisarea else "",
			"dialog_asteptat": self.dialog_asteptat if self.asteapta_afisarea else "",
			"asteptare_s": max(0, int(_acum() - self.pornita)) if self.asteapta_afisarea else 0,
			"termen_afisare_s": max(0, int(self.pana_afisare - _acum())) if self.asteapta_afisarea else 0}


_intrebare = [None]
# Corelare TV/web si dupa repornirea interfetei: o pagina veche nu raspunde unei intrebari noi cu acelasi nr.
# 48 de biti raman intregi exacti si in JavaScript.
_intrebareNr = [int.from_bytes(os.urandom(6), "big")]
_lacatIntrebare = threading.Lock()
_cerereIntrebare = threading.local()


def _asteaptaCerereaIntrebare(gata, cerere):
	"""Buget privat pe executie. Numai asteaptaRaspuns poate comunica un termen nou,
	finit; tastatura singura nu tine in viata un broker blocat in alta operatie."""
	contact_la = _acum()
	while not gata.is_set():
		with _lacatIntrebare:
			ses = cerere["sesiune"]
			if not cerere["anulata"] and (ses._stop.is_set() or _sesiune is not ses
					or not ses.activa() or ses.expirata()):
				cerere["anulata"] = True
				# Trezim asteptarea reala, dar si curatarea de dupa ea ramane limitata.
				q = cerere["q"]
				if q is not None and not q.gata.is_set():
					q.fara = "oprita"
					q.gata.set()
				cerere["pana"] = min(cerere["pana"], _acum() + TERMEN_CERERE_MARJA_S)
			ramas = cerere["pana"] - _acum()
		if ramas <= 0:
			return gata.is_set()
		# Fara lacatul intrebarii pe durata retelei. Nu cerem operatii noi, nu atingem
		# termenul omului si nu deducem o cadere din absenta sondajelor de cereri.
		if not cerere["anulata"] and not gata.is_set() and _acum() >= contact_la:
			ses._contactInAsteptare()
			contact_la = _acum() + INTREBARE_CONTACT_S
		gata.wait(min(0.5, ramas))
	return True


def varianteIntrebare(text):
	"""Variantele unei intrebari: "Da|Nu|Nu știu" -> (chei, etichete), aceleasi; fara text, Nu / Da (etichetele traduse
	in limba receptorului). None cand forma nu e buna (una sau peste INTREBARE_VARIANTE_MAX, goale, prea lungi, la fel)."""
	if not text:
		return [c for c, _e in INTREBARE_DA_NU], [_t(e) for _c, e in INTREBARE_DA_NU]
	parti = [p.strip() for p in str(text).split("|")]
	if not 2 <= len(parti) <= INTREBARE_VARIANTE_MAX or len(set(parti)) != len(parti) \
			or any(not p or len(p) > INTREBARE_VARIANTA_SEMNE for p in parti):
		return None
	return parti, parti


def formaIntrebare(text):
	"""Variantele si raspunsul scris cerute de echipa: (chei, etichete, scris). Fara "*": ca varianteIntrebare (scris
	False). "*" singur: ([], [], True); "Da|Nu|*": (["Da", "Nu"], ["Da", "Nu"], True), "*" oriunde in lista. None cand
	forma nu e buna: "*" de doua ori, peste INTREBARE_VARIANTE_MAX bucati cu tot cu "*", variante goale, prea lungi sau
	la fel; fara "*" una singura sau niciuna ramane rea, ca pana acum."""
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
	"""Variantele cerute de echipa au "*" (raspunsul scris)."""
	return INTREBARE_SCRIS in [p.strip() for p in str(variante or "").split("|")]


def secundeCitire(text):
	"""MSG1412A: timpul de citit in plus al unei intrebari lungi (din 0.8.2 pana la 2000 de semne, intr-o fereastra
	derulata): o secunda la INTREBARE_CITIRE_SEMNE semne peste INTREBARE_TEXT_SCURT, cel mult INTREBARE_CITIRE_MAX_S. O
	intrebare scurta (pana la 200 de semne, ca pana acum) nu primeste nimic. Acelasi calcul in termenCerere (bucla
	sesiunii asteapta cererea cu atat mai mult)."""
	n = len(text) if isinstance(text, str) else 0
	if n <= INTREBARE_TEXT_SCURT:
		return 0
	return min(INTREBARE_CITIRE_MAX_S, (n - INTREBARE_TEXT_SCURT) // INTREBARE_CITIRE_SEMNE)


def secundeIntrebare(text):
	"""Cat sta intrebarea deschisa: secundele cerute, intre INTREBARE_MIN_S si INTREBARE_MAX_S (firul sesiunii nu ia alta
	cerere cat asteapta); fara ele, INTREBARE_IMPLICIT_S."""
	try:
		s = int(text) if text not in (None, "") else INTREBARE_IMPLICIT_S
	except (TypeError, ValueError):
		s = INTREBARE_IMPLICIT_S
	return max(INTREBARE_MIN_S, min(INTREBARE_MAX_S, s))


def puneIntrebare(text, variante="", secunde="", asteapta_afisarea=False):
	"""Intrebarea noua (Intrebare), cea deschisa de acum; una ramasa deschisa se inchide fara raspuns ("inlocuita").
	None cand variantele nu au forma buna (formaIntrebare: si raspunsul scris, "*")."""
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
	"""Controlerul TV preia intrebarea; apelurile publice fara controler raman compatibile."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or q.gata.is_set():
			return False
		if q.afisata_la is None and not q.aratata and not q.scria:
			q.asteapta_afisarea = True
		return True


def amanaAfisarea(q, motiv, dialog=""):
	"""Motiv controlat, publicabil fara titlul sau continutul ecranului utilizatorului."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or not _intrebareVie(q) or not q.asteapta_afisarea or q.ramasS() <= 0:
			return False
		q.motiv_afisare = motiv if motiv in ("concluzii", "mesaj", "interfata", "navigator", "deschidere") else "interfata"
		q.dialog_asteptat = dialog if dialog in ("HdsAsistentaConcluzii", "MessageBox") else ""
		return True


def textAsteptareIntrebare(q):
	return _t({
		"concluzii": N_("Întrebarea așteaptă închiderea concluziilor. Timpul de răspuns nu a început."),
		# MSG1412A: mesajul lung al echipei (fereastra lui sta pana la OK) se citeste intai
		"mesaj": N_("Întrebarea așteaptă închiderea mesajului. Timpul de răspuns nu a început."),
		"navigator": N_("Întrebarea așteaptă predarea ecranului de către navigator. Timpul de răspuns nu a început."),
		"deschidere": N_("Întrebarea așteaptă afișarea dialogului. Timpul de răspuns nu a început."),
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
	# Numai sub _lacatIntrebare. Nu se rearmeaza la revenirea de la tastatura.
	if q.asteapta_afisarea:
		q.afisata_la = _acum()
		q.pana = q.afisata_la + q.secunde
		q.asteapta_afisarea = False


def _intrebareVie(q):
	# Sub lacat: inclusiv raspunsul web sosit inainte sa se trezeasca firul de asteptare.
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
	"""Numai dupa confirmarea GUI: acelasi obiect, aceeasi sesiune si buget tehnic netrecut."""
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
	"""Intrebarea care asteapta raspunsul ({"id", "text", "variante", "ramas_s"}, pentru pagina web), sau None."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.ramasS() <= 0:
			return None
		return q.public()


def raspundeIntrebare(nr, index, de_la="televizor"):
	"""Raspunsul omului (indicele variantei) la intrebarea nr, de pe televizor sau din web: primul castiga, iar o
	intrebare inchisa, alta sau un indice din afara listei nu primesc nimic. -> True cand raspunsul a fost luat."""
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
	"""Textul scris de om, pe un singur rand: semnele de control (randuri noi, tab) devin spatii, spatiile se strang, cel
	mult INTREBARE_SCRIS_SEMNE semne. Octetii vin din UTF-8."""
	if isinstance(text, bytes):
		text = text.decode("utf-8", "replace")
	text = "".join(" " if ord(c) < 0x20 or 0x7f <= ord(c) < 0xa0 else c for c in str(text or ""))
	return " ".join(text.split())[:INTREBARE_SCRIS_SEMNE].strip()


def raspundeIntrebareText(nr, text, de_la="televizor"):
	"""Raspunsul scris al omului la intrebarea nr (numai la o intrebare cu "*"), de pe televizor sau din web: primul
	raspuns castiga (si fata de o varianta); un text gol, o intrebare inchisa sau alta nu primesc nimic. -> True cand
	raspunsul a fost luat."""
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
	"""Aceeasi amprenta intreaga ca la inregistrare; fara model, nume sau inscriere drept inlocuitor."""
	try:
		b = _beta()
		return str(b.amprenta() or "") if b is not None else ""
	except Exception:
		return ""


def ciornaInceput(identitate):
	"""Numai text local, propus pentru confirmare; nu este o cerere executabila."""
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
	"""Chemata sub lacatul intrebarii, numai pentru raspunsul acceptat al sesiunii curente."""
	identitate = getattr(q, "identitate_ciorna", "")
	if not identitate:
		return
	ses = q.sesiune
	ses.cerere_inceput = {"amprenta": identitate, "text": text, "scris": bool(scris)}
	try:
		if not scris:
			# O alta alegere inlocuieste cererea veche, inclusiv pentru urmatorul Start.
			if os.path.exists(CIORNA_INCEPUT_FISIER):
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


def cerereInceputReluata():
	"""Raspunsul confirmat al sesiunii reluate, niciodata ciorna altei sesiuni."""
	ses = sesiune()
	d = getattr(ses, "cerere_inceput", None)
	if not isinstance(d, dict) or not d.get("amprenta") or d["amprenta"] != identitateCiornaInceput():
		return ""
	return ("raspuns scris: " if d.get("scris") else "raspuns: ") + curataRaspunsScris(d.get("text", ""))


def retineTextInceput(nr, text, de_la="televizor"):
	"""Text in lucru, exclusiv al intrebarii initiale curente; nu este un raspuns confirmat."""
	text = Broker.mascheaza(curataRaspunsScris(text))
	with _lacatIntrebare:
		q = _intrebare[0]
		if q is None or q.id != nr or not getattr(q, "inceput", False) or not q.scris or q.gata.is_set() \
				or q.sesiune is not _sesiune or _sesiune is None or not _sesiune.activa():
			return False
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
	"""Intrebarea nr, daca e inca deschisa (pentru fereastra de pe televizor: intoarcerea de la tastatura), altfel None."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or q.ramasS() <= 0:
			return None
		return q


def incepeScrisul(nr, de_la="televizor", text=None, ordine=None, tastatura=False):
	"""Tastatura TV opreste cronometrul pana la inchidere. Celelalte taste pastreaza pauza finita.
	Oprirea sesiunii si raspunsul din cealalta interfata raman imediate."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if not _intrebareVie(q) or q.id != nr or not q.scris or q.ramasS() <= 0:
			return False
		if de_la == "web" and ordine is not None:
			if type(ordine) is not int or ordine <= q.ciorna_ordine:
				return False
			q.ciorna_ordine = ordine
		# O tasta din web dovedeste interactiunea chiar daca TV inca asteapta afisarea.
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
			q.ciorna = curataRaspunsScris(text)
		pana = _acum() + INTREBARE_SCRIS_S
		if pana > q.pana:
			q.pana = pana
			q.prelungita = True
	return True


def gataScrisul(nr, de_la=None, ordine=None):
	"""Tastatura raspunsului s-a inchis (raspuns, EXIT, text gol): omul nu mai scrie."""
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
			q.pana = (_acum() if q.tastatura_deschisa else
				min(_acum(), q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S)) + q.ramas_scris
			q.ramas_scris = None
			q.scria = False
		q.tastatura_deschisa = False
		q.ciorna = ""
		return True


def inchideIntrebarea(nr, motiv):
	"""Intrebarea nr se inchide fara raspuns (motiv: exit, standby, nearatata...). -> True daca era inca deschisa."""
	with _lacatIntrebare:
		q = _intrebare[0]
		if q is None or q.id != nr or q.gata.is_set():
			return False
		q.fara = motiv
		q.ciorna = ""
		q.gata.set()
	return True


def _inchideLaTermen(q):
	"""Verifica termenul sub acelasi lacat ca deschiderea tastaturii."""
	with _lacatIntrebare:
		if _intrebare[0] is not q or q.gata.is_set() or q.ramasS() > 0:
			return False
		if q.scria:
			q.pana = q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S + q.ramas_scris
			q.scria = False
			q.ramas_scris = None
		q.fara = 'nearatata' if q.asteapta_afisarea else 'termen'
		if q.fara == 'termen' and q.ciorna:
			q.raspunsScris = q.ciorna
			q.raspunsPartial = True
			q.de_la = q.scria_de_la
			q.dupa_s = max(0, int(_acum() - q.pornita))
			q.ciorna = ""
		q.gata.set()
		return True


def asteaptaRaspuns(q, stop=None, pas=0.5):
	"""Pe firul sesiunii: asteapta raspunsul la q pana la termen; iese indata ce asistenta se opreste (stop, sesiunea
	nu mai e activa sau i-a trecut timpul). Apoi intrebarea nu mai e deschisa nicaieri. -> q."""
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
					and q.sesiune is cerere["sesiune"] and q.scris and not q.asteapta_afisarea:
				# Acelasi termen ca ramasS/gataScrisul, fara rotunjirea ultimei fractiuni.
				pana = (q.ultima_tasta_scris + INTREBARE_SCRIS_PAUZA_S + q.ramas_scris
					if q.scria and q.ultima_tasta_scris is not None and q.ramas_scris is not None else q.pana)
				if q.scria and q.tastatura_deschisa and q.ramas_scris is not None:
					pana = _acum() + q.ramas_scris
				cerere["pana"] = max(cerere["pana"], pana + TERMEN_CERERE_MARJA_S)
		pana = q.pana_afisare if q.asteapta_afisarea else q.pana
		q.gata.wait(max(0.05, pas if q.scria else min(pas, pana - _acum())))
	with _lacatIntrebare:
		if _intrebare[0] is q:
			_intrebare[0] = None
	return q


def textRaspunsIntrebare(q):
	"""Raspunsul cererii, pentru echipa (romana fara diacritice, ca restul brokerului): (0, "raspuns: Da ...") sau
	(1, "(fara raspuns ...)"); niciodata un raspuns din timpul trecut sau din EXIT. Raspunsul scris (0.7.8):
	(0, 'raspuns scris: "..." (pe televizor, dupa N s)')."""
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
		"standby": "intrebarea nu s-a aratat: receptorul e in standby",
		"nearatata": "intrebarea nu s-a aratat in timpul tehnic de asteptare; timpul de raspuns nu a inceput",
	}
	if q.fara == "nearatata" and q.motiv_afisare:
		motive["nearatata"] += "; " + textAsteptareIntrebare(q)
		if q.dialog_asteptat:
			motive["nearatata"] += " [dialog=%s]" % q.dialog_asteptat
	return 1, "(%s)" % motive.get(q.fara, "fara raspuns: %s%s" % (q.fara or "?", pe_tv))


# cate cereri refuzate (fara semnatura buna) isi tine minte o sesiune, ca sa nu le scrie in jurnal la fiecare intrebare
REFUZATE_MAX = 64


def _amprentaCerere(exterior):
	"""Amprenta unei cereri asa cum a venit de la server (pentru _refuzate), si cand are o forma gresita."""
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
	"""Numele op-ului dintr-o cerere NEVERIFICATA (numai pentru raspunsul de refuz), sau "?" cand nu are forma unui op."""
	try:
		octeti = base64.b64decode((exterior or {}).get("c", "").encode("ascii"), validate=True)
		op = json.loads(octeti.decode("ascii")).get("op")
	except Exception:
		return "?"
	return op if isinstance(op, str) and re.match(r"^[a-z][a-z0-9-]{0,31}\Z", op) else "?"


# ---------------------------------------------------------------- starea globala (o sesiune deodata) si observatorii

_sesiune = None
_eroare_pornire = ""
_observatori = []
_lacat = threading.Lock()


def _anunta():
	# observatorii ating interfata enigma2 (ferestre, eTimer, setText): enigma2 NU e sigur intre fire, deci chemam
	# observatorii NUMAI pe firul principal. Schimbarile facute de firul sesiunii se vad oricum: si banda, si ecranul
	# citesc starea la fiecare secunda din ceasul lor. Primul _anunta (INREGISTRARE) e inca pe firul principal (din
	# porneste(), inainte de pornirea firului), deci porneste ceasul benzii.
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
	"""(reusit, mesaj): porneste o sesiune daca nu merge deja una si daca functia e disponibila. Fara efect daca o
	sesiune e deja activa. nevoie/detalii: "Cu ce te ajutam?" (optionale, vezi curataNevoie)."""
	global _sesiune, _eroare_pornire
	if not disponibil():
		return False, _t("Funcția nu e disponibilă pe această imagine.")
	# asistenta porneste si cu pagina unui modul deschisa in navigator (captura e refuzata cat navigatorul e pe ecran,
	# deci echipa nu o vede)
	with _lacat:
		if _sesiune is not None and _sesiune.activa():
			return False, _t("Asistența merge deja.")
		_eroare_pornire = ""
		# ce facea echipa in sesiunea de dinainte nu trece la cea noua (banda spunea „lucrează acum” pentru o sesiune
		# abia pornita, inca neaprobata, cu cererile celei vechi)
		_ultimControl[0] = None
		_terminat[0] = None
		_ultimulMesaj[0] = None
		ses = Sesiune(nivel, durata_min, limba, SERVER, de_la=de_la, versiune_text=versiune_text, ctx=ctx,
			nevoie=nevoie, detalii=detalii)
		_sesiune = ses
	ses.porneste()
	return True, _t("Asistența a pornit.") if ses.id else _t(TEXT_VERIFICA)


def opreste(motiv="de om"):
	"""(reusit, mesaj): opreste sesiunea de acum, daca exista."""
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
	"""(reusit, mesaj): durata sesiunii de acum schimbata fara s-o opreasca, socotita de acum (una din DURATE_PRIMITE; pe
	ecran si in web se aleg numai DURATE_MIN); mesajul e noul "Pornită până la ..." (textPana). Fara intrebari."""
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
	"""True cand sesiunea id_sesiune s-a oprit la cererea omului (televizor, web, fereastra concluziilor)."""
	o = _ultimaOprire[0]
	return bool(o and id_sesiune and o.get("id") == id_sesiune and str(o.get("motiv") or "").startswith("de om"))


def fereastraVeche(intrare):
	"""True cand fereastra concluziilor (sau cea de sfarsit, „Asistența s-a oprit la cererea ta”) e a altei sesiuni decat
	cea care merge acum: nu se mai deschide singura, fiindca omul ar crede ca s-a oprit asistenta de acum (oprita si
	pornita din nou din meniu: fereastra celei vechi venea peste cea noua). Galben „Ultimele
	concluzii” le arata oricand. O sesiune noua fara id inca (abia pornita) e tot alta sesiune."""
	ses = _sesiune
	if not intrare or ses is None or not ses.activa():
		return False
	id_f = intrare.get("id")
	return bool(id_f) and id_f != getattr(ses, "id", None)


# ultimul mesaj al echipei (op "mesaj") in sesiunea de acum: {"id", "text", "ora"} (banda paginilor web)
_ultimulMesaj = [None]
# cat timp il arata banda web dupa ce a venit
MESAJ_WEB_S = 600


def ultimulMesaj():
	"""Ultimul mesaj al echipei, cand e al sesiunii care merge acum si a venit in ultimele MESAJ_WEB_S secunde:
	{"text", "ora"}; altfel None."""
	m = _ultimulMesaj[0]
	ses = _sesiune
	if not m or ses is None or not ses.activa() or m.get("id") != getattr(ses, "id", None):
		return None
	if _oraPerete() - m.get("ora", 0) > MESAJ_WEB_S:
		return None
	return {"text": m.get("text") or "", "ora": m.get("ora", 0)}


# ---------------------------------------------------------------- concluziile echipei (op "concluzii")

TEXT_CONCLUZII = N_("Ce am găsit și ce am făcut")
TEXT_MULTUMIM = N_("Mulțumim că ne-ai lăsat să te ajutăm.")
TEXT_ULTIMELE_CONCLUZII = N_("Ultimele concluzii")


def curataConcluzii(text):
	"""Textul concluziilor gata de aratat: randurile pastrate, fara caractere de control sau de formatare, spatiile
	de la capetele randurilor scoase, cel mult doua randuri goale la rand, cel mult CONCLUZII_MAX semne."""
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
	"""Scrie concluziile (curatate) in CONCLUZII_FISIER (0600) si intoarce intrarea {"text", "ora", "id"}, sau None
	cand textul e gol. Chemata de pe firul sesiunii (op "concluzii")."""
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
	"""Ultimele concluzii primite ({"text", "ora", "id"}) sau None."""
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
	"""Textul ferestrei: concluziile, apoi multumirile; pentru concluziile sesiunii de acum, si cum se termina: pana
	cand merge si ca Rosu o opreste; la sfarsitul ei (sfarsit=True), ca s-a oprit si nu mai e nimic de facut."""
	if not intrare:
		return ""
	if intrare.get("de_om"):
		# oprita de om (CR4): confirmarea cu multumirea, apoi concluziile de pana atunci sau ca nu s-a ajuns la ele
		return "%s\n\n%s" % (_t(TEXT_OPRITA_DE_OM), intrare.get("text") or _t(TEXT_FARA_CONCLUZII))
	text = "%s\n\n%s" % (intrare.get("text") or "", _t(TEXT_MULTUMIM))
	if sfarsit:
		text += "\n" + _t(TEXT_OPRITA_GATA)
	elif concluziiDeAcum(intrare):
		text += "\n%s %s" % (textPana(_sesiune), _t(TEXT_ROSU_OPRESTE))
	return text


def concluziiDeAcum(intrare):
	"""True cand concluziile sunt ale sesiunii care merge acum (Rosu din fereastra lor o opreste)."""
	ses = _sesiune
	return bool(intrare) and ses is not None and ses.activa() and bool(getattr(ses, "id", None)) and 		intrare.get("id") == ses.id


def stareConcluzii():
	"""Pentru pagina web: {"text", "ora_text"} sau None."""
	c = ultimeleConcluzii()
	if not c:
		return None
	return {"text": c["text"], "ora_text": oraSfarsit(c["ora"]) if c["ora"] else ""}


# ---------------------------------------------------------------- copia setarilor: „Pune înapoi cum era”

# tasta Albastra pe receptor si butonul din pagina web
TEXT_PUNE_INAPOI = N_("Pune înapoi cum era")
# ziua si ora copiei, sus in textul ecranului si in pagina web, cat exista copia (si dupa oprire)
TEXT_COPIE_DIN = N_("Copia setărilor făcută când a intrat echipa: %s.")
# randurile jurnalului sesiunii, dupa incercarea copiei
TEXT_COPIE_FACUTA = N_("copia setărilor făcută înainte de orice schimbare")
TEXT_COPIE_RATATA = N_("copia setărilor nu s-a putut face: %s")
# randul jurnalului sesiunii cand prima schimbare a echipei asteapta copia (citirile au plecat deja, ASI7)
TEXT_ASTEAPTA_COPIA = N_("aștept copia setărilor înainte de prima schimbare")
# cat asteapta prima cerere de control dupa copia setarilor (Sesiune._asteapta_copia)
TERMEN_COPIE_S = 30


def _copie():
	"""Components.HdsCopieSetari (copia, lista copiilor, cererea de punere la loc), sau None fara el; probele de pe PC
	pun modulul lor in sys.modules."""
	try:
		from Components import HdsCopieSetari
		return HdsCopieSetari
	except Exception as e:
		_jurnal("copia setarilor: %s" % e)
		return None


def mediuCopie():
	"""Locul copiei de asistenta, in forma mediilor lui HdsCopieSetari (copii(), cere_punerea): medii() da numai
	stickurile si discurile montate, deci acesta se da de aici."""
	return {"punct": DOSAR_COPIE, "id": DOSAR_COPIE, "fel": "disc", "eticheta": "", "dispozitiv": "",
		"actualizare": False, "nume": _t("Asistență de la distanță")}


# copia gasita (dictul lui HdsCopieSetari.copii), tinuta cat nu se schimba dosarul copiilor: stare() e chemata in
# fiecare secunda de ecran si la 3 secunde de pagina web; "fara_schimbari": SEMN_FARA_SCHIMBARI era langa ea (citit o
# data cu copia, adus la zi de _scoateSemnul: numai acest proces il scrie si il sterge)
_copieTinuta = {"cheie": None, "copie": None, "fara_schimbari": False}


def _caleSemn():
	return os.path.join(DOSAR_COPIE, SEMN_FARA_SCHIMBARI)


def copieAsistenta():
	"""Copia setarilor facuta de asistenta ({"id", "data_text", "acest", ...} ca in HdsCopieSetari.copii), sau None."""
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
	"""Copia pentru "Pune înapoi cum era": copia de asistenta numai dupa prima schimbare a echipei (fara
	SEMN_FARA_SCHIMBARI langa ea), altfel None."""
	c = copieAsistenta()
	if c is None or _copieTinuta.get("fara_schimbari"):
		return None
	return c


def _scoateSemnul():
	"""Prima cerere de control a sesiunii (Sesiune._face_cerere): semnul copiei se sterge, deci Albastru apare. Daca
	stergerea nu merge, Albastru apare oricum in interfata de acum (un Albastru in plus nu strica; unul lipsa dupa o
	schimbare, da). Nu arunca."""
	_copieTinuta["fara_schimbari"] = False
	try:
		cale = _caleSemn()
		if os.path.lexists(cale):
			os.remove(cale)
			_jurnal("copia setarilor: prima schimbare a echipei, Pune inapoi cum era se poate cere")
	except Exception as e:
		_jurnal("copia setarilor, semnul: %s" % type(e).__name__)


def faCopieAsistenta(text_setari=None, fara_schimbari=False):
	"""Copia setarilor in DOSAR_COPIE, cu HdsCopieSetari.fa_copia (garda de spatiu a ei ramane: fara loc, nimic scris).
	Intai dosarul intreg se sterge (copia veche si un .part ramas dupa o cadere de curent), apoi se face din nou (0700:
	copia are parolele Wi-Fi). fel "automata": citeste_descriere arata orice alta valoare decat "automata" ca "făcută de
	mână". fara_schimbari (copia de la intrarea echipei, Sesiune._copia_inainte): SEMN_FARA_SCHIMBARI se scrie inaintea
	copiei, deci Albastru nu apare pana la prima cerere de control. Pe firul sesiunii. -> (ok, motiv scurt pentru
	jurnal)."""
	C = _copie()
	if C is None:
		return False, "HdsCopieSetari"
	_copieTinuta.update(cheie=None, copie=None, fara_schimbari=False)
	try:
		if os.path.islink(DOSAR_COPIE):
			os.remove(DOSAR_COPIE)
		shutil.rmtree(DOSAR_COPIE, ignore_errors=True)
		os.makedirs(DOSAR_COPIE, mode=0o700, exist_ok=True)
		if fara_schimbari:
			with open(_caleSemn(), "w") as f:
				f.write("Pune inapoi cum era: dupa prima schimbare a echipei\n")
		rez = C.fa_copia(DOSAR_COPIE, text_setari, "automata")
	except Exception as e:
		_jurnal("copia setarilor: %s" % e)
		return False, type(e).__name__
	finally:
		_copieTinuta.update(cheie=None, copie=None)
	if isinstance(rez, dict) and rez.get("ok"):
		return True, ""
	mesaje = (rez.get("mesaje") if isinstance(rez, dict) else None) or ["?"]
	return False, str(mesaje[0]).strip().rstrip(".")


def stareCopie():
	"""Pentru ecran si pagina web: {"data_text", "text" (ziua si ora copiei), "intrebare" (aceeasi ca la "Copia
	setărilor": HdsCopieSetari.text_intrebare_punere)} sau None cand nu e copie sau echipa n-a schimbat inca nimic
	(copieDePusInapoi)."""
	c = copieDePusInapoi()
	C = _copie()
	if c is None or C is None:
		return None
	return {"data_text": c.get("data_text", ""), "text": _t(TEXT_COPIE_DIN) % c.get("data_text", ""),
		"intrebare": C.text_intrebare_punere(c)}


def cerePunereaInapoi():
	"""„Pune înapoi cum era”: cererea de punere la loc a copiei de asistenta (HdsCopieSetari.cere_punerea). Repornirea
	interfetei o cere cel care cheama (ecranul sau pagina web, ca la „Copia setărilor”); copia o pune la loc enigma2.sh
	(HdsCopieSetari.pornire), fara cod nou de punere. Sesiunea nu se opreste: jurnalul ei spune ce s-a cerut, iar dupa
	repornire se reia singura (fisierul de stare ramane). -> (ok, mesaj)."""
	C = _copie()
	c = copieAsistenta()
	if C is None or c is None:
		return False, _t("Copia nu mai este pe mediu.")
	if copieDePusInapoi() is None:
		# echipa n-a schimbat inca nimic (o pagina web ramasa deschisa de la copia dinainte): nimic de pus inapoi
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
	"""Starea pentru ecran si pentru pagina web; "copie": copia pentru „Pune înapoi cum era” (stareCopie) sau None."""
	try:
		from Components import HdsStareRetea
		# PZR0512A: fara paza rutei video (omul nu are ce face cu ea; echipa o are in op info)
		diagnostic = HdsStareRetea.diagnostic(asistenta=True)
	except ImportError:
		diagnostic = ""
	ses = _sesiune
	if ses is None:
		return {"stare": OPRIT, "disponibil": disponibil(), "durate": list(DURATE_MIN),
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
		"disponibil": True,
		"nivel": ses.nivel,
		"cod": ses.cod if ses.stare == ASTEAPTA else None,
		"ramas_s": ses.ramasS(),
		"permanent": ses.permanenta(),
		"pana_la": ses.pana_la_ora,
		"pana_text": textPana(ses),
		# ce face echipa acum ("lucrează acum" / "a terminat..." / ""), ca pe banda de sus
		"activitate": textActivitate(ses),
		# randul de sub "Pornită până la ..." pe ecranul asistentei, cat e conectata (textConectat), altfel ""
		"rand_conectat": textConectat(ses),
		"jurnal": ses.jurnal.ultimele(40) if ses.jurnal else [],
		"durate": list(DURATE_MIN),
		"durata_implicita": DURATA_IMPLICITA_MIN,
		# durata sesiunii (minute; 0 = permanent) si alegerile cu textele lor, pentru "Schimbă durata" (ecran si web)
		"durata": ses.durata_min,
		"alegeri_durata": alegeriDurata(),
		# intrebarea echipei care asteapta raspunsul (op "intrebare"), pentru pagina web, sau None
		"intrebare": intrebareDeschisa() if ses.activa() else None,
	}


# ---------------------------------------------------------------- reluarea dupa repornirea interfetei

def reia(ctx=None):
	"""Chemat de mytest.py la pornirea interfetei: daca exista un fisier de stare cu ora de sfarsit inca nevenita (sau
	o sesiune permanenta), reia sesiunea cu aceeasi durata si aceeasi ora de sfarsit, si dupa o repornire a interfetei,
	si dupa una a receptorului intreg. Nu face niciun apel decat daca omul a pornit asistenta si n-a oprit-o
	(fisierul exista numai atunci)."""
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
	# 0.7.8 (ASL): de ce a tacut sesiunea (iesirea ceruta, caderea, receptorul repornit), din semnul iesirii sau din lipsa lui
	cauza, tacere = _cauzaReluarii(s)
	reluari = _reluariDin(s) + [dict({"cauza": cauza}, **({"tacere_s": tacere} if tacere is not None else {}))]
	pana = s.get("pana_la_ora")
	pauza = s.get("pauza_server_ora")
	pauza = pauza if type(pauza) in (int, float) and 0 <= _oraPerete() - pauza < float("inf") else None
	if pana is not None and pauza is not None:
		pana += _oraPerete() - pauza
	if pana is not None and pana - _oraPerete() <= 0:
		try:
			os.remove(STARE_FISIER)
		except Exception:
			pass
		# timpul ales a trecut cat interfata (sau receptorul) era oprita: pana in 0.7.7 fisierul se stergea fara nicio urma,
		# iar serverul o vedea numai "expirat"; acum un rand si POST inchide, pe un fir (reteaua poate fi inca oprita)
		_inchideDupaTermen(s, cauza, reluari)
		return
	try:
		durata = int(s.get("durata_min", DURATA_IMPLICITA_MIN))
	except (TypeError, ValueError):
		durata = DURATA_IMPLICITA_MIN
	if durata == DURATA_PERMANENTA and pana is not None:
		durata = DURATA_IMPLICITA_MIN          # o stare stricata nu face o sesiune permanenta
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
		# Stim ca executia a inceput, dar nu daca ea a cerut repornirea ori a fost intrerupta de alta cauza.
		text = ("%s %d: intrerupta la repornire; interfata a repornit inainte de raspuns; "
			"rezultatul executiei este necunoscut; nu se reia") % (cerere["op"], cerere["seq"])
		ses.raspuns_netrimis = ses._corp_raspuns(cerere["seq"], cerere["op"], Broker.Rezultat(1, text=text))
		ses.cerere_inceputa = None
	# fara numar in fisier: sesiune pornita de o versiune dinainte de 0.8.0 (serverul n-are numarul ei), se reia fara el
	ses.nonce = s.get("nonce") if isinstance(s.get("nonce"), str) and re.match(r"^[0-9a-f]{32}\Z", s["nonce"]) else ""
	ses.pana_la_ora = pana
	# durata schimbata inainte de repornire si neajunsa la server: firul o trimite din nou (_trimiteDurata)
	ses.durata_netrimisa = bool(s.get("durata_netrimisa")) or pauza is not None
	if pauza is not None and not ses.permanenta():
		ses._pauza_server_mono = _acum()
		ses._fara_server_din = _acum()
	ses._ancoreazaCeasul()
	# copia setarilor deja incercata pentru aceasta sesiune: nu se mai face (Sesiune._copia_inainte)
	ses.copie_pentru = s.get("copie") if isinstance(s.get("copie"), str) else None
	# dupa o repornire a receptorului intreg dosarul temporar al jurnalului nu mai exista: altul nou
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
		# repornirea a venit inainte de aprobare: codul ramane acelasi, receptorul asteapta mai departe
		ses.cod = re.sub(r"\D", "", str(s.get("cod")))[:6]
	ses.reluari = reluari[-RELUARI_MAX:]
	with _lacat:
		_sesiune = ses
	ses._pune_stare(ASTEAPTA if asteapta else CONECTAT)
	try:
		_jurnal("reluata dupa %s%s, ultima cerere %d" % (cauza,
			(", %d s fara interfata" % tacere) if tacere is not None else "", ses.ultim_seq))
	except Exception:
		pass
	# reluarile tinute minte (si dupa inca o repornire); semnul iesirii se sterge, ca o cadere de mai tarziu sa nu para iesire
	ses._scrie_stare()
	ses._fir = threading.Thread(target=ses._bucla_dupa_reluare, name="HdsAsistenta")
	ses._fir.daemon = True
	ses._fir.start()


def _bucla_dupa_reluare(self):
	try:
		if self.stare == ASTEAPTA and not self._asteapta_aprobare():
			return
		self._bucla_cereri()
	except Exception as e:
		_jurnal("reluare: %s" % e)
		if self._firulMeu():
			self.opreste("eroare: %s" % type(e).__name__)
	finally:
		# ASF0612A: un fir inlocuit de paza nu curata sesiunea, care merge mai departe pe firul nou
		if self._firulMeu():
			self._pune_stare(OPRIT)
			self._curata(self._scrieOprirea())
			_uita(self)


Sesiune._bucla_dupa_reluare = _bucla_dupa_reluare


# ---------------------------------------------------------------- de ce a tacut sesiunea (0.7.8, ASL)

def _cauzaIesire(cod):
	"""Cauza unei iesiri cerute, dupa codul ei (Screens/Standby.QUIT_*): "repornirea interfetei", "oprirea
	receptorului"...; "iesire cod N" pentru celelalte, "iesire fara cod" cand nu se stie (quitMainloop chemat direct)."""
	try:
		cod = int(cod)
	except (TypeError, ValueError):
		return "iesire fara cod"
	return CAUZE_IESIRE.get(cod, "iesire cod %d" % cod)


def _codIesire():
	"""Codul iesirii care incepe (acelasi pe care il da HdsPaznic lui hds-watchdog.py) sau None."""
	try:
		from Components import HdsPaznic
		return HdsPaznic._codIesireCeruta()
	except Exception:
		return None


def laIesire(cod="implicit"):
	"""Din mytest.py, cand bucla interfetei s-a oprit (dupa HdsPaznic.iesireInceputa): cu o sesiune activa, semnul
	iesirii (codul cerut si ceasul monoton) intra in fisierul ei de stare, ca reia() de la pornirea urmatoare sa spuna de
	ce a tacut sesiunea. Fara sesiune activa nu scrie nimic, iar o sesiune oprita intre timp nu se reinvie (_scrie_stare
	cu numai_daca_exista). Fara retea, fara asteptare; nu arunca."""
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


def _cauzaReluarii(s):
	"""(cauza, tacere_s sau None) pentru o sesiune gasita in fisierul de stare la pornirea interfetei: cu semnul iesirii,
	iesirea ceruta (si, in aceeasi pornire a receptorului, cat a durat pauza, pe ceasul monoton); fara semn, dar cu
	dosarul sesiunii din /tmp inca acolo, interfata a cazut (sau a fost oprita din afara); fara semn si fara dosar,
	receptorul a pornit din nou fara iesirea interfetei (curentul, butonul, o cadere a sistemului). Un fisier scris de o
	versiune fara semn (fara "semn_iesire") nu spune nimic: necunoscut."""
	dosar = s.get("dosar")
	aceeasi_pornire = bool(dosar) and isinstance(dosar, str) and os.path.isdir(dosar)
	iesire = s.get("iesire")
	if isinstance(iesire, dict):
		tacere = None
		if aceeasi_pornire:
			try:
				tacere = max(0, int(_acum() - float(iesire.get("mono"))))
			except (TypeError, ValueError):
				tacere = None
		return _cauzaIesire(iesire.get("cod")), tacere
	if not s.get("semn_iesire") or not dosar:
		return CAUZA_NECUNOSCUTA, None
	return (CAUZA_CADERE if aceeasi_pornire else CAUZA_FARA_IESIRE), None


def _reluariDin(s):
	"""Reluarile de dinainte, din fisierul de stare, curatate (o forma rea nu opreste reluarea)."""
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
	"""Reluarile pentru jurnal: "repornirea interfetei (12 s), cadere a interfetei"."""
	return ", ".join("%s (%d s)" % (r["cauza"], r["tacere_s"]) if "tacere_s" in r else r["cauza"]
		for r in reluari[-RELUARI_MAX:])


def motivCuReluari(motiv, reluari):
	"""Motivul opririi pentru server si jurnal: cheia de acum ("de om (ecran)", "termen", "eroare: X"...), iar dupa o
	reluare cu cauza stiuta si ultima cauza: "de om (ecran) (reluata: cadere a interfetei)", "(reluata 3x: ...)". Cel mult
	MOTIV_MAX semne, ca tiparul motivului de pe server (_MOTIV_OPRIRE din server.py) sa-l pastreze."""
	motiv = str(motiv or "necunoscut")
	stiute = [r for r in (reluari or []) if r.get("cauza") and r.get("cauza") != CAUZA_NECUNOSCUTA]
	if stiute:
		n = len(reluari)
		motiv += " (reluata%s: %s)" % (" %dx" % n if n > 1 else "", stiute[-1]["cauza"])
	return motiv[:MOTIV_MAX]


def _inchideDupaTermen(s, cauza, reluari):
	"""Sesiunea din fisierul de stare a trecut de ora de sfarsit cat interfata (sau receptorul) era oprita: un rand in
	jurnalul interfetei si POST inchide cu motivul "termen (oprita: <cauza>)", pe un fir (reteaua poate porni dupa
	interfata: PAUZE_INCHIDE_S). Nu arunca."""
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
