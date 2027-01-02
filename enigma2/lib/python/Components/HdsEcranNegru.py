# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEcranNegru.py: why the TV channel screen is black. A single mechanism for all cases, used by the message in the
# middle of the screen (Screens/HdsEcranNegru.py), by playback error windows when the message is turned off in
# settings (Screens/InfoBarGenerics.py, InfoBarServiceErrorPopupSupport), and by the web interface
# (Plugins/Extensions/HdsWebControl/ecran_negru_web.py).
#
# Trei parti:
# - analyze(d): verdict from a state snapshot (a simple dictionary), without anything from enigma2, so it is
#   verified on PC. Order: nothing running (channel blocked with parental code), tuning error (tuner busy, tuner
#   unset), antenna motor, frequency without PAT / SID missing from PAT / PMT missing, no signal (with level and
#   quality), named image format (PMT has only one video track that the decoder does not know, e.g., AV1, H.266 VVC,
#   AVS2, AVS3: immediately, without waiting, with name from kernel, iServiceInformation.sPisteNecunoscute), then, only
#   after PRAG_IMAGINE seconds without image: unknown image format (PMT without video track), data service,
#   encrypted channel not decrypted, free channel without image. Radio has no message (its screen is the station
#   background). A pause (timeshift) or PiP stop any verdict. IP streams in lists (IPTV via servicedvb) receive only
#   the named format (FEL_FLUX), without analysis action.
# - Tracker: collects the snapshot from the rendered service on the enigma2 thread, once per second while waiting for the image
#   or seeing a message, and once every two seconds while the image is streaming; no disk or network access. "Image is
#   streaming" is detected: on HiSilicon from the decoder frame counter (/proc/hisi/msp/vdecNN, "VFMW->VPSS AcquireFrame" OK:
#   increments as frames exit the decoder, stays still when packets are encrypted or missing), otherwise from evVideoSizeChanged
#   received after evStart or from video height (unreliable on some drivers, so only in the area not showing the message).
#   A decreasing counter (restarted decoder) does not count as an image.
#   Prefer the live decoder frame count once it has advanced twice. On drivers without a working counter,
#   fall back to video PTS. Neither a format event nor a transient timestamp proves continued playback.
#   DM900, the node /proc/stb/vmpeg/0/pts contains video PTS - STC = difference. Only the first field measures the
#   image; zero is a valid measurement from boot, and video size does not replace the valid counter.
# - The existing opaque OSD background covers a held DVB picture after PRAG_FOND without frames. On encrypted
#   services, allow it to return after PRAG_IMAGINE without progress even if a timestamp changed briefly.
#   Radio, PiP, paused playback and IP services do not use this background. Poll faster only while it is visible.
# - texts: simple phrase for everyone to understand, the action (button) where it helps, and the technical detail, smaller.
#   Same texts on TV, in error windows, and on the web.
#
# Status for web (ultima_stare) and action requested from web (fapta_web) pass through _STARE, set by the window
# on the TV. Setting: config.usage.hds_ecran_negru (setup.xml, usage section), SystemInfo["HdsEcranNegru"].
# Audio-only channels (0.7.5): a TV channel that has no video track but has audio receives the verdict NUMAI_SUNET,
# without waiting: at DVB (and IP streams via servicedvb) after PMT (no video track, no unknown video track named by
# kernel, with audio track), at streams via GStreamer (4097 and others) after the number of video tracks reported by
# servicemp3 (getInfo(sUser+17), -1 while unknown) and audio tracks; without the number of tracks (other playback service),
# after PRAG_SUNET_FLUX seconds without image and without video codec; NOT via ServiceApp's gstplayer (player_fara_marime:
# 5001, or 4097 replaced by ServiceApp with gstplayer), which for live streams never sends the image size, even though
# the decoder shows it (0.8.0, OZG1, ozgurc67: radio screen over an IPTV channel that was working, without closing).
# The verdict is received by Screens/HdsEcranNegru.py: radio screen as
# background (Screens/HdsEcranRadio.py, numaiSunet) and screen saver (Screens/ScreenSaver.py), after the "For audio-only
# channels" setting (Components/HdsRadioSetari.py); the message is seen only without the radio screen. Stream
# analysis (Components/HdsAnalizaFlux.py) links to "data" and "format" verdicts: action F_ANALIZA, and the photo
# receives what was already found (d["analysis"]: what the service sends, type of unknown video track), so analiza()
# remains without reads. Automatic start of analysis: config.usage.hds_analiza_flux ("automatic").
# Decryption steps (Components/HdsPasiDecriptare.py, setting config.usage.hds_pasi_decriptare, disabled by default):
# with the setting on, the channel photo notes them (noteaza_din) and receives live rows (d["steps"]), which the ENCRYPTED
# verdict takes under the message (v["steps"]); with the setting off, nothing is called.
#
# messages only state what was measured. "No signal" no longer gives advice about
# the cable or weather (the cause is unknown to the receiver); when the motor antenna movement is unknown, the message no longer says
# the antenna is rotating or that the image will appear after it arrives, but that the command was sent and the receiver is
# waiting for the signal (d["rotor_plecare_nestiuta"], from plecare_nestiuta()).
# A different carrier locked by verification or just before a zap confirms the dish position.
# Report reception on this receiver only. A missing lock does not prove that the broadcast stopped.

import os
import time

# ---------------------------------------------------------------- thresholds (seconds)

PRAG_SEMNAL = 4.0      # after evStart with no signal caught: "No signal" (normal tuning takes under a second)
PRAG_IMAGINE = 6.0     # no new frames for this many seconds (from boot or last frame): black screen
PRAG_CADRE = 3.0       # new frames in the last this many seconds: image is streaming
PRAG_INGHET = 4.0      # Two normal polling intervals without a new frame.
PRAG_SUNET_FLUX = 8.0  # stream via other rendering service, without video track count: audio only after this many seconds
URMARIRE_FLUX_S = 30.0 # stream via GStreamer without image and without verdict is monitored for this many more seconds
PAS_ASTEPTARE_MS = 1000
PAS_IMAGINE_MS = 2000
RAPID_MAX = 14              # PRF0212C: beats only with frame counter (~28 s) between two full snapshots black
# background: without any new frame for this many seconds since change (all successful zaps measured on Vu+ Duo 4K SE
# in support 888733 yielded image in 0.7-2.9 s), then quick frame check while background is visible
PRAG_FOND = 4.0
PAS_FOND_MS = 300
# lib/service/servicedvb.cpp: getInfo(sUser + INFO_PTS) = video PTS (31 bits), -1 without PTS, -2 without decoder
INFO_PTS = 40
INFO_PTS_NECONFIRMAT = 44
INFO_CADRE = 47
# off in 0.8.2: the count of the displayed frames has not been seen yet on a receiver (Vu+ and the other Broadcom boards), so the
# background goes by the PTS there, as in 0.8.0
CONTOR_CADRE = False
MAX_ETICHETE = 4
MAX_CAID_DETALIU = 6
# "Tuner is busy": how many recordings are named (others: "and N more") and how many letters at most a name has
MAX_INREGISTRARI = 2
NUME_INREGISTRARE = 36

FEL_DVB = ("s", "c", "t", "a")
# HTTP sources have no local tuner verdict. The relay can report scrambled video directly.
FEL_FLUX = "ip"
# service types with image (DVB): SD, MPEG-2 HD, AVC SD/HD, HEVC, and 0x86 used by some operators for HD
TV_STYPES = (1, 0x11, 0x16, 0x19, 0x1F, 0x20, 0x86)
RADIO_STYPES = (2, 10)

# ---------------------------------------------------------------- verdict codes (same in web)

BLOCAT = "blocat"
FARA_TUNER = "fara_tuner"
TUNER_NESETAT = "tuner_nesetat"
# channel satellite is set on a tuner, but the transponder requires a tuner that selects the stream (multistream: stream 1..255 or
# a chosen PLS sequence) and no tuner set to the satellite knows how (lib/dvb/hdsmultistream.h, cereTunerMultistream)
MULTISTREAM_FARA_TUNER = "multistream_fara_tuner"
# zap on a satellite only reachable by USALS motor, with antenna location not established (Components/HdsLocul.py)
LOC_NESTABILIT = "loc_nestabilit"
# zap on a USALS satellite that is below the horizon from the established antenna location (location written incorrectly, e.g., hemispheres
# swapped): kernel does not receive the satellite (NimManager.SecConfigure, hdsSubOrizont), so no command to the motor
SUB_ORIZONT = "sub_orizont"
ANTENA = "antena"
FARA_SEMNAL = "fara_semnal"
FRECVENTA_GOALA = "frecventa_goala"
# Historical identifier used by DVB-I backup and web. Missing SID does not prove station move.
POST_MUTAT = "post_mutat"
FARA_PMT = "fara_pmt"
FORMAT = "format"
DATE = "date"
CRIPTAT = "criptat"
FARA_IMAGINE = "fara_imagine"
DECODOR_VIDEO = "decodor_video"
NUMAI_SUNET = "numai_sunet"
# DVB-T2 channel from satellite via local relay: T2 binary has not yet opened session 8001 on carrier (pause, limit,
# or connection), so lack of PAT says nothing about frequency (OC2, Abertis 30W: 45-54 s after player)
T2_PORNESTE = "t2_porneste"
T2_PURTATOR = "t2_purtator"
# FAL1612K (AS1031, Duo 4K Lite with a list made for the terrestrial tuner of an SF8008): a native terrestrial or cable
# reference (DVB-T/T2 namespace 0xEEEExxxx, DVB-C 0xFFFFxxxx, no stream path) on a receiver without any tuner of that
# kind. Before: no message at all (no transponder in lamedb -> unknown kind) or "the tuner is not set" (wrong advice).
FARA_TUNER_TIP = "fara_tuner_tip"
CODURI = (BLOCAT, FARA_TUNER, TUNER_NESETAT, MULTISTREAM_FARA_TUNER, LOC_NESTABILIT, SUB_ORIZONT, ANTENA, FARA_SEMNAL, FRECVENTA_GOALA, POST_MUTAT, FARA_PMT,
	FORMAT, DATE, CRIPTAT, FARA_IMAGINE, DECODOR_VIDEO, NUMAI_SUNET, T2_PORNESTE, T2_PURTATOR, FARA_TUNER_TIP)

# actions (button on TV and web)
F_CAUTA_TP = "cauta_tp"          # rescan on channel transponder
F_CAUTA = "cauta"                # reception type search screen (satellite, cable, terrestrial)
F_INREGISTRARI = "inregistrari"  # timer and recording list
F_COD = "cod"                    # parental code, again
F_TUNER = "tuner"                # tuner settings
F_ANALIZA = "analiza"            # stream analysis (data service, unknown format)
F_LOC = "loc"                    # tuner location selection (Screens/HdsLocul.py)
F_MODULE = "module"              # CAM setup screen (Screens/CamSetup.py), for ICAM without SoftCSA
F_SATELIT = "satelit"            # FAL1612K: the same programme from our satellite bouquet (Hds/DabT2/buchete.pereche_satelit)
F_ASCUNDE = "ascunde"            # web only: like EXIT on TV
F_CANAL_T2 = "canal_t2"
# FAH1612Q (AS1030): removes the dead bouquet entry (SID missing from the PAT on 2 zaps) that has a live twin with the same
# name in the same bouquet, then plays the twin (Components/HdsCanaleMutate.py, scoate)
F_SCOATE = "scoate_intrare"
FAPTE = (F_CAUTA_TP, F_CAUTA, F_INREGISTRARI, F_COD, F_TUNER, F_ANALIZA, F_LOC, F_MODULE, F_CANAL_T2, F_SCOATE, F_SATELIT)

# tuning errors, by eDVBServicePMTHandler event names (sDVBState)
E_FARA_TUNER = "fara_tuner"
E_ACORDARE = "acordare"
E_FARA_PAT = "fara_pat"
E_FARA_SID = "fara_sid"
E_FARA_PMT = "fara_pmt"
E_CONFIGURARE = "configurare"
NUME_EVENIMENTE = (("eventNoResources", E_FARA_TUNER), ("eventTuneFailed", E_ACORDARE), ("eventNoPAT", E_FARA_PAT),
	("eventNoPATEntry", E_FARA_SID), ("eventNoPMT", E_FARA_PMT), ("eventMisconfiguration", E_CONFIGURARE))


def N_(text):
	"""Marker for xgettext, no effect: text is translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# ---------------------------------------------------------------- texts

TITLURI = {
	BLOCAT: N_("Canal blocat"),
	FARA_TUNER: N_("Tunerul este ocupat"),
	TUNER_NESETAT: N_("Tunerul nu e setat pentru acest canal"),
	MULTISTREAM_FARA_TUNER: N_("Tunerul nu poate alege fluxul"),
	LOC_NESTABILIT: N_("Locul antenei nu e stabilit"),
	SUB_ORIZONT: N_("Satelitul nu se vede din locul antenei"),
	ANTENA: N_("Antena se rotește"),
	FARA_SEMNAL: N_("Fără semnal"),
	FRECVENTA_GOALA: N_("Datele canalelor nu au fost primite"),
	POST_MUTAT: N_("Canal negăsit în datele primite"),
	FARA_PMT: N_("Canalul nu răspunde"),
	FORMAT: N_("Imagine într-un format necunoscut"),
	DATE: N_("Serviciu de date"),
	CRIPTAT: N_("Acces condiționat"),
	FARA_IMAGINE: N_("Fără imagine"),
	DECODOR_VIDEO: N_("Semnal prezent, dar fără imagine"),
	NUMAI_SUNET: N_("Numai sunet"),
	T2_PORNESTE: N_("Pornește fluxul DVB-T2"),
	T2_PURTATOR: N_("DVB-T2 din satelit"),
	FARA_TUNER_TIP: N_("Receptorul nu are tuner terestru"),
}

TEXTE = {
	BLOCAT: N_("Canalul este blocat cu codul pentru părinți."),
	FARA_TUNER: N_("Tunerul este folosit acum pe altă frecvență, pentru o înregistrare sau o transmisie în rețea, și nu poate porni acest canal."),
	TUNER_NESETAT: N_("Niciun tuner nu e setat să primească acest canal. Verifică setările tunerului."),
	MULTISTREAM_FARA_TUNER: N_("Satelitul e setat corect, dar acest canal emite în multistream (mai multe fluxuri pe aceeași frecvență), iar tunerul setat pe acest satelit nu poate alege fluxul. Canalul merge pe un tuner cu multistream."),
	LOC_NESTABILIT: N_("Acest satelit se recepționează numai cu motorul USALS, iar motorul nu știe unde ești, deci antena nu se rotește. Apasă OK și alege țara și orașul."),
	SUB_ORIZONT: N_("Din locul antenei scris în setări, acest satelit e sub orizont, deci motorul nu rotește antena spre el. Probabil emisfera (Nord sau Sud) ori partea față de Greenwich (Est sau Vest) e aleasă greșit. Apasă OK și verifică locul antenei."),
	# only what was measured (advice about cable or weather can be wrong when the cause is
	# unknown)
	FARA_SEMNAL: N_("Receptorul nu recepționează semnalul acestui canal."),
	FRECVENTA_GOALA: N_("Receptorul nu a primit la timp tabela PAT cu lista serviciilor. Lipsa ei nu confirmă oprirea emisiei. Poți căuta din nou canalele."),
	POST_MUTAT: N_("Canalul cerut nu apare în tabela PAT primită acum. Datele pot fi vechi sau pot aparține altui flux. O căutare nouă poate actualiza lista de canale."),
	FARA_PMT: N_("Canalul nu trimite datele de pornire. Poate e oprit acum sau s-a mutat. O căutare nouă pe această frecvență îl poate găsi."),
	FORMAT: N_("Canalul trimite imaginea într-un format pe care acest receptor nu îl poate reda."),
	DATE: N_("Acest serviciu nu are imagine și nici sunet. Trimite numai date, de exemplu actualizări sau ghidul programelor."),
	CRIPTAT: N_("Canalul este criptat. Niciun modul de acces condiționat nu îl decriptează."),
	FARA_IMAGINE: N_("Canalul nu trimite imagine acum. Emisia poate fi oprită sau canalul s-a mutat."),
	DECODOR_VIDEO: N_("Dacă imaginea lipsește și pe canalele necriptate, încearcă o repornire completă a receptorului."),
	NUMAI_SUNET: N_("Canalul trimite acum numai sunet, fără imagine."),
	T2_PORNESTE: N_("Receptorul pornește fluxul DVB-T2 din satelit. Canalul apare după ce tunerul primește datele."),
	T2_PURTATOR: N_("Acest semnal transportă mai multe canale DVB-T2. Poți deschide canalul din buchetul DVB-T2 din satelit."),
	FARA_TUNER_TIP: N_("Acest canal e din lista terestră (DVB-T/T2), iar receptorul nu are tuner terestru, deci nu îl poate porni."),
}
# FAL1612K: the cable variant of the verdict, and the satellite twin (name of the channel in our bouquet)
T_FARA_TUNER_CABLU_TITLU = N_("Receptorul nu are tuner de cablu")
T_FARA_TUNER_CABLU = N_("Acest canal e din lista de cablu (DVB-C), iar receptorul nu are tuner de cablu, deci nu îl poate porni.")
T_PERECHE_SATELIT = N_("Același program vine și din satelit: %s, în lista %s.")
D_FARA_TUNER_TIP = N_("referință %s; tunerele receptorului: %s")
T_T2_PORNESTE_SEC = N_("Receptorul pornește fluxul DVB-T2 din satelit. Tunerul se conectează în %d secunde.")
T_ANTENA_SPRE = N_("Antena se rotește spre %s. Imaginea apare după ce ajunge.")
T_ANTENA = N_("Antena se rotește. Imaginea apare după ce ajunge.")
# antenna departure unknown (after boot, flash, forgotten position): calmly states where the antenna is going (MOT1)
T_COMANDA_TITLU = N_("Antena se mută")
T_COMANDA_SPRE = N_("Antena se mută pe %s. Poziția de dinainte nu e cunoscută; imaginea apare după ce ajunge.")
T_COMANDA = N_("Antena se mută. Poziția de dinainte nu e cunoscută; imaginea apare după ce ajunge.")
T_DOAR_SUNET = N_("Se aude doar sunetul.")
T_CRIPTAT_ECM = N_("Canalul este criptat. Accesul condiționat răspunde, dar imaginea nu se decriptează.")
T_ACCES_NECONFIRMAT = N_("Canalul este criptat. Receptorul nu poate confirma primirea cheii.")
T_ACCES_REFUZAT = N_("Canalul este criptat. Cererea de acces a fost refuzată.")
T_ACCES_EXPIRAT = N_("Canalul este criptat. Răspunsul la cererea de acces a întârziat.")
T_CHEIE_PRIMITA = N_("Receptorul a primit cheia, dar imaginea lipsește.")
T_INREGISTREAZA = N_("Se înregistrează: %s")
T_FORMAT_TITLU = N_("Imagine în formatul %s")
T_FORMAT_NUMIT = N_("Canalul trimite imaginea în formatul %s, pe care acest receptor nu îl poate reda.")
T_SI_INCA = N_("și încă %d")
T_PAT_ACORDARE_TITLU = N_("Semnalul canalului nu este confirmat")
T_PAT_ACORDARE = N_("Tunerul nu confirmă semnalul acestui canal. Canalul cerut nu apare în tabela PAT primită acum; verifică semnalul înainte de o căutare nouă.")
T_PAT_INCEPUT_TITLU = N_("Se verifică datele canalului")
# FAH1612Q (AS1030): the same name is on another, live entry of the bouquet; this entry is an old copy
T_PAT_GEAMAN = N_("Canalul cerut lipsește din tabela PAT de mai multe ori. În listă există alt canal cu același nume, pe același satelit. Intrarea aceasta pare veche; o poți scoate din listă și pornește celălalt canal.")
D_PAT_GEAMAN = N_("SID negăsit în PAT la mai multe porniri; alt canal cu același nume în buchet")
T_PAT_INCEPUT = N_("Canalul cerut nu apare în tabela PAT primită la începutul acordării. Receptorul verifică în continuare datele canalului.")
T_SDT_TITLU = N_("Canal în pauză")
T_SDT_TEXT = N_("Canalul nu emite acum. Încearcă din nou mai târziu.")
T_SDT_DETALIU = N_("SID prezent în SDT, absent din PAT")
T_PAT_ALT_FLUX = N_("Canalul nu apare pe transponderul recepționat acum. Pe această frecvență sunt alte canale. Poți actualiza lista cu o nouă căutare.")
D_PAT_ALT_FLUX = N_("TSID primit %04X, în listă %04X")

FAPTE_TEXT = {
	F_CAUTA_TP: N_("Caută din nou pe această frecvență"),
	F_CAUTA: N_("Caută canalele din nou"),
	F_INREGISTRARI: N_("Arată înregistrările"),
	F_COD: N_("Introdu codul"),
	F_TUNER: N_("Deschide setările tunerului"),
	F_ANALIZA: N_("Analizează fluxul"),
	F_CANAL_T2: N_("Deschide canalul din buchet"),
	F_LOC: N_("Alege locul antenei"),
	F_MODULE: N_("Deschide modulele de acces"),
	F_SCOATE: N_("Scoate intrarea veche din listă"),
	F_SATELIT: N_("Deschide varianta din satelit"),
}
T_ARATA_ANALIZA = N_("Arată analiza fluxului")
T_DATE_STIUT = N_("Acest serviciu nu are imagine și nici sunet. Trimite: %s.")
T_SE_ANALIZEAZA = N_("Se analizează fluxul...")
ANALIZA_OK, ANALIZA_AUTOMAT = "ok", "automat"
ALEGERI_ANALIZA = ((ANALIZA_OK, N_("La apăsarea OK")), (ANALIZA_AUTOMAT, N_("Automat")))

T_DETALIU = N_("Detaliu tehnic: %s")
DETALII = {
	FARA_TUNER: N_("niciun tuner liber"),
	TUNER_NESETAT: N_("configurarea tunerului nu se potrivește canalului"),
	MULTISTREAM_FARA_TUNER: N_("transponder multistream (%s); tunerele setate pe satelit (%s) nu au multistream"),
	LOC_NESTABILIT: N_("USALS fără locul antenei; nucleul nu primește satelitul"),
	SUB_ORIZONT: N_("USALS: satelitul e sub orizont din locul antenei; nucleul nu primește satelitul"),
	FRECVENTA_GOALA: N_("PAT necitit în timpul așteptat"),
	POST_MUTAT: N_("SID negăsit în PAT"),
	FARA_PMT: N_("PMT necitit în timpul așteptat"),
	FORMAT: N_("nicio pistă video cunoscută în PMT (de exemplu AVS2, VVC sau AV1)"),
}
D_ACORDARE = N_("acordarea a eșuat")
T_REINCEARCA_ACORDAREA = N_("Nu am prins semnalul. Reîncerc automat acordarea, fără să rotesc antena.")
D_REINCEARCA_SERVICIUL = N_("Reîncerc automat pornirea canalului.")
D_TUNER_PE = N_("tunerul %s nu recepționează pe %s")
D_TIP_SERVICIU = N_("tipul serviciului %s, fără piste video și audio")
D_FURNIZOR = N_("Furnizor: %s")
D_PISTA_FARA_IMAGINE = N_("semnal bun, pista video %d fără imagine")

T_SEMNAL = N_("Semnal")
T_CALITATE = N_("Calitate")
T_INDEMN = N_("EXIT ascunde mesajul")
# motor antenna is in place (another transponder of the satellite is caught), but channel transponder is not
# broadcasting MOT1 (26.11 23:05, rain): antenna proven in place, receiver retunes without rotating antenna
T_SEMNAL_SLAB_TITLU = N_("Semnal slab")
T_SEMNAL_SLAB = N_("Semnal slab, reîncerc...")
# AS717 (vuuno4kse, 7.0W): level measured without sync; level alone does not confirm reception, so only checks, no
# verdict about antenna or cable
T_NIVEL_FARA_LOCK = N_("Tunerul măsoară un nivel, dar nu se sincronizează. Nivelul singur nu confirmă recepția. Verifică satelitul ales și setările LNB/DiSEqC, apoi legăturile cablului (cu receptorul oprit) și orientarea antenei.")
T_TP_NU_EMITE = N_("Transponderul acestui canal nu se recepționează acum. Antena e la locul ei. Receptorul a prins alt transponder pe același satelit.")
D_TP_PRINS = N_("alt transponder se recepționează: %s")
# antenna on different satellite (AS26, support for GigaBlue UHD Quad 4K Pro): tuner catches signal on two or more frequencies of the satellite, but
# caught streams do not have channels from the list (SID not found in PAT); see flux_strain_noteaza and _alt_satelit
T_ALT_SAT_TITLU = N_("Antena pare îndreptată spre alt satelit")
T_ALT_SAT = N_("Tunerul %s prinde semnal, dar nu de la %s: pe frecvențele lui vin alte emisiuni decât cele din lista de canale. Antena legată la tunerul %s pare îndreptată spre alt satelit sau cablul ei e în altă mufă. Verifică antena și cablul, cu receptorul oprit.")
D_ALT_SAT = N_("tunerul %s: SID negăsit în PAT pe %s")
T_SAT_PRIMIT = N_("Antena pare orientată spre %s în loc de %s. Verifică portul DiSEqC sau poziția motorului.")
T_SAT_NECUNOSCUT = N_("Semnalul diferă de cel din listă. E posibil să recepționezi alt satelit. Verifică portul DiSEqC sau poziția motorului.")
D_SAT_PRIMIT = N_("TSID/ONID primit %04X/%04X, în listă %04X/%04X")


def _curat(text, n=120):
	"""Text received from satellite: no control characters, truncated."""
	try:
		t = text if isinstance(text, str) else str(text)
	except Exception:
		return u""
	return u"".join(c if c >= u" " else u" " for c in t)[:n].strip()


def _scurt(text, n):
	"""Text truncated to `n` letters, with "..." at the end when truncated."""
	return text if len(text) <= n else text[:max(1, n - 1)].rstrip() + u"…"


def _lista_inregistrari(nume):
	""""Tagesschau, Sportschau live: Bundesliga, 5. Spiel... and 1 more": first MAX_INREGISTRARI names, shortened, then
	how many remain."""
	nume = [n for n in nume if n]
	aratate = [_scurt(n, NUME_INREGISTRARE) for n in nume[:MAX_INREGISTRARI]]
	text = u", ".join(aratate)
	rest = len(nume) - len(aratate)
	if rest > 0:
		text = text + u" " + _t(T_SI_INCA) % rest
	return text


def _fapta(cod_fapta, text=None):
	return {"id": cod_fapta, "text": text or _t(FAPTE_TEXT[cod_fapta])} if cod_fapta else None


def _detaliu(*parti):
	parti = [p for p in parti if p]
	return _t(T_DETALIU) % u" · ".join(parti) if parti else u""


def _verdict(cod, d, text=None, fapta=None, detaliu=u"", etichete=None, bare=False, fapta_text=None, titlu=None):
	v = {
		"cod": cod,
		"canal": _curat(d.get("canal") or u""),
		"titlu": titlu if titlu is not None else _t(TITLURI[cod]),
		"text": text if text is not None else _t(TEXTE[cod]),
		"etichete": list(etichete or []),
		"semnal": None,
		"calitate": None,
		"fapta": _fapta(fapta, fapta_text),
		"detaliu": detaliu,
		"ref": d.get("ref"),
	}
	if bare:
		v["semnal"] = _procent(d.get("nivel"))
		v["calitate"] = _procent(d.get("calitate"))
	if d.get("reincercare_serviciu") and cod in (FARA_TUNER, TUNER_NESETAT, FRECVENTA_GOALA, POST_MUTAT, FARA_PMT, FARA_SEMNAL):
		v["text"] += u"\n" + _t(D_REINCEARCA_SERVICIUL)
	return v


def _procent(v):
	try:
		v = int(v)
	except (TypeError, ValueError):
		return None
	return max(0, min(100, v)) if v >= 0 else None


def _fapta_cautare(d):
	"""Rescan on the same frequency where it can be done directly (satellite, cable), otherwise search screen."""
	return F_CAUTA_TP if d.get("fel") in ("s", "c") and d.get("tp_cautare") else F_CAUTA


def _etichete_criptare(d):
	"""Channel encryption system names, in order of CAIDs, at most MAX_ETICHETE labels; when multiple
	systems exist, the last label says how many remain ("+2")."""
	nume = []
	for n in d.get("sisteme") or []:
		n = _curat(n, 32)
		if n and n not in nume:
			nume.append(n)
	if len(nume) > MAX_ETICHETE:
		aratate = nume[:MAX_ETICHETE - 1]
		return aratate + [u"+%d" % (len(nume) - len(aratate))]
	return nume


def _caid_text(caids):
	lista = []
	for c in caids or []:
		try:
			lista.append(u"%04X" % (int(c) & 0xFFFF))
		except (TypeError, ValueError):
			continue
	if not lista:
		return u""
	rest = len(lista) - MAX_CAID_DETALIU
	text = u"CAID " + u", ".join(lista[:MAX_CAID_DETALIU])
	return text + (u" +%d" % rest if rest > 0 else u"")


def _tip_serviciu_text(stype):
	try:
		return u"0x%02X" % int(stype)
	except (TypeError, ValueError):
		return u"?"


STARI_FARA_SEMNAL = ("FAILED", "LOSTLOCK", "TUNING", "IDLE")


def semnal_prins(lock, stare):
	"""True / False based on board lock bit (FE_HAS_LOCK, read now); when board doesn't provide it, based on
	enigma2 tuner state; None when nothing is known (then "No signal" is not said)."""
	if lock == 1:
		return True
	if lock == 0:
		return False
	stare = (stare or "").upper()
	if stare == "LOCKED":
		return True
	if stare in STARI_FARA_SEMNAL:
		return False
	return None


def analizeaza(d):
	"""Verdict for snapshot `d` (see Urmaritor.fotografie), or None when screen is not black or not yet known.
	Verdict: {code, channel, title, text, labels, signal, quality, action: {id, text} | None, detail}."""
	if not d:
		return None
	if d.get("pauza") or d.get("pip"):
		return None
	if d.get("nimic"):
		if d.get("blocat"):
			return _verdict(BLOCAT, d, fapta=F_COD)
		return None
	if d.get("radio"):
		return None
	if d.get("releu_fara_cheie"):
		return _verdict(CRIPTAT, d, text=_t(N_("Canalul nu primește cheie.")))
	if d.get("rezerva") and d.get("imagine") is not True and (d.get("secunde") or 0) >= PRAG_SEMNAL:
		return _verdict(FARA_SEMNAL, d, text=d["rezerva"], titlu=_t(N_("Tunerul de rezervă din rețea")))
	if d.get("fel") == FEL_FLUX:
		numit = _format_numit(d, analiza=False)
		if numit is None and numai_sunet(d):
			return _verdict(NUMAI_SUNET, d)
		return numit
	if d.get("fel") not in FEL_DVB:
		return None
	if d.get("imagine") is True:
		return None
	if d.get("fara_tuner_tip"):
		# FAL1612K: no tuner of this kind at all; nothing else (signal, tables, tuner settings) can explain it better
		return _verdict_fara_tuner_tip(d, d["fara_tuner_tip"])
	eroare = d.get("eroare")
	secunde = d.get("secunde") or 0.0
	if eroare == E_FARA_TUNER:
		text = _t(TEXTE[FARA_TUNER])
		nume = [_curat(n, 60) for n in (d.get("inregistrari") or []) if n]
		if nume:
			text = text + u"\n" + _t(T_INREGISTREAZA) % _lista_inregistrari(nume)
		return _verdict(FARA_TUNER, d, text=text, fapta=F_INREGISTRARI, detaliu=_detaliu(_t(DETALII[FARA_TUNER])))
	if eroare == E_CONFIGURARE and d.get("sub_orizont"):
		return _verdict(SUB_ORIZONT, d, fapta=F_LOC, detaliu=_detaliu(_t(DETALII[SUB_ORIZONT])))
	if eroare == E_CONFIGURARE and d.get("loc_nestabilit"):
		return _verdict(LOC_NESTABILIT, d, fapta=F_LOC, detaliu=_detaliu(_t(DETALII[LOC_NESTABILIT])))
	if eroare == E_CONFIGURARE and d.get("multistream_fara_tuner"):
		m = d["multistream_fara_tuner"]
		detaliu = _detaliu(_t(DETALII[MULTISTREAM_FARA_TUNER]) % (m.get("flux") or u"?", m.get("tunere") or u"?"))
		# tuner settings help only when the receiver has a multistream tuner (satellite can be set on it)
		return _verdict(MULTISTREAM_FARA_TUNER, d, fapta=F_TUNER if m.get("alt_tuner") else None, detaliu=detaliu)
	if eroare == E_CONFIGURARE:
		return _verdict(TUNER_NESETAT, d, text=d.get("avertisment_buchete"), fapta=F_TUNER,
			detaliu=_detaliu(_t(DETALII[TUNER_NESETAT])))
	if d.get("rotor") and d.get("fel") == "s":
		spre = _curat(d.get("rotor_spre") or u"", 60)
		if d.get("rotor_plecare_nestiuta"):
			# departure unknown: neither direction nor arrival time; text remains calm (MOT1)
			text = _t(T_COMANDA_SPRE) % spre if spre else _t(T_COMANDA)
			return _verdict(ANTENA, d, text=text, titlu=_t(T_COMANDA_TITLU))
		text = _t(T_ANTENA_SPRE) % spre if spre else _t(T_ANTENA)
		return _verdict(ANTENA, d, text=text)
	if eroare == E_FARA_PAT and d.get("t2_criptat"):
		# DVB-T2 channel from satellite via local relay with stream only encrypted (BISS without key, Abertis 30W): frequency
		# transmits, but relay has nothing to decrypt; not "Frequency transmits nothing" with a new search
		return _verdict(CRIPTAT, d, text=_t(TEXTE[CRIPTAT]))
	if eroare == E_FARA_PAT and d.get("t2_porneste") is not None:
		# T2 relay has not yet opened session 8001 on carrier: nothing for human to do, no new search
		sec = d["t2_porneste"]
		text = _t(T_T2_PORNESTE_SEC) % sec if sec > 0 else _t(TEXTE[T2_PORNESTE])
		return _verdict(T2_PORNESTE, d, text=text)
	if eroare == E_FARA_PAT:
		return _verdict(FRECVENTA_GOALA, d, fapta=F_CAUTA, detaliu=_detaliu(_t(DETALII[FRECVENTA_GOALA])))
	if eroare == E_FARA_SID:
		# A missing PAT entry alone does not establish whether the service is off air.
		if semnal_prins(d.get("lock", -1), d.get("stare_tuner")) is False:
			return _verdict(POST_MUTAT, d, titlu=_t(T_PAT_ACORDARE_TITLU), text=_t(T_PAT_ACORDARE),
				detaliu=_detaliu(_t(DETALII[POST_MUTAT])), bare=True)
		if d.get("sid_in_sdt"):
			return _verdict(POST_MUTAT, d, titlu=_t(T_SDT_TITLU), text=_t(T_SDT_TEXT),
				detaliu=_detaliu(_t(T_SDT_DETALIU)))
		if d.get("verifica_zap") or (d.get("secunde") is not None and secunde < PRAG_SEMNAL):
			return _verdict(POST_MUTAT, d, titlu=_t(T_PAT_INCEPUT_TITLU), text=_t(T_PAT_INCEPUT),
				detaliu=_detaliu(_t(DETALII[POST_MUTAT])))
		if d.get("alt_satelit"):
			return _verdict_alt_satelit(POST_MUTAT, d)
		if d.get("geaman") and semnal_prins(d.get("lock", -1), d.get("stare_tuner")) is True:
			# FAH1612Q (AS1030): an old copy of a channel whose live twin is in the bouquet; OK removes this entry
			return _verdict(POST_MUTAT, d, text=_t(T_PAT_GEAMAN), fapta=F_SCOATE, detaliu=_detaliu(_t(D_PAT_GEAMAN)))
		if d.get("alt_flux_pat"):
			return _verdict(POST_MUTAT, d, text=_t(T_PAT_ALT_FLUX), fapta=_fapta_cautare(d),
				detaliu=_detaliu(_t(DETALII[POST_MUTAT]), _t(D_PAT_ALT_FLUX) % d["alt_flux_pat"]))
		return _verdict(POST_MUTAT, d, fapta=_fapta_cautare(d), detaliu=_detaliu(_t(DETALII[POST_MUTAT])))
	if eroare == E_FARA_PMT:
		return _verdict(FARA_PMT, d, fapta=_fapta_cautare(d), detaliu=_detaliu(_t(DETALII[FARA_PMT])))
	prins = semnal_prins(d.get("lock", -1), d.get("stare_tuner"))
	if (eroare == E_ACORDARE or prins is False) and secunde >= PRAG_SEMNAL:
		# only measured facts (level and quality in bars, tuner and frequency in detail), no assumed causes
		if d.get("alt_satelit") and not d.get("tp_nu_emite"):
			# other satellite frequencies caught on this tuner with foreign streams: antenna seems to be on another satellite
			return _verdict_alt_satelit(FARA_SEMNAL, d, bare=True)
		text = _t(TEXTE[FARA_SEMNAL])
		parti = []
		if d.get("tp_text"):
			parti.append(_t(D_TUNER_PE) % (d.get("tuner") or u"A", _curat(d["tp_text"], 90)))
		if eroare == E_ACORDARE:
			parti.append(_t(D_ACORDARE))
		if d.get("tp_nu_emite"):
			text = _t(T_TP_NU_EMITE)
			parti.append(_t(D_TP_PRINS) % _curat(d["tp_nu_emite"], 60))
		elif d.get("avertisment_buchete"):
			return _verdict(FARA_SEMNAL, d, text=d["avertisment_buchete"], fapta=F_TUNER,
				detaliu=_detaliu(*parti), bare=True)
		elif d.get("semnal_slab") and (d.get("stare_tuner") != "FAILED" or d.get("reincercare_acordare")):
			# A past lock alone does not mean another attempt is pending.
			return _verdict(FARA_SEMNAL, d, text=_t(T_SEMNAL_SLAB), titlu=_t(T_SEMNAL_SLAB_TITLU), detaliu=_detaliu(*parti),
				bare=True)
		elif d.get("reincercare_acordare"):
			text = _t(T_REINCEARCA_ACORDAREA)
		elif d.get("fel") == "s" and (d.get("nivel") or 0) > 0 and d.get("calitate") == 0:
			text = _t(T_NIVEL_FARA_LOCK)
		return _verdict(FARA_SEMNAL, d, text=text, detaliu=_detaliu(*parti), bare=True)
	if prins is False:
		return None
	numit = _format_numit(d)
	if numit is not None:
		return numit
	if numai_sunet(d):
		return _verdict(NUMAI_SUNET, d)
	if d.get("imagine") is None or (d.get("negru_de") or 0.0) < PRAG_IMAGINE:
		return None
	if not d.get("pmt"):
		return None
	video = (d.get("video_pid") or -1) > 0
	audio = (d.get("audio_pid") or -1) > 0
	if not video:
		if not audio and d.get("fel") == "s" and d.get("piste_necunoscute"):
			ref_t2 = canal_t2(d.get("ref"), d["piste_necunoscute"])
			if ref_t2:
				v = _verdict(T2_PURTATOR, d, fapta=F_CANAL_T2)
				v["ref_t2"] = ref_t2
				return v
		a = d.get("analiza") or {}
		fapta_text = _t(T_ARATA_ANALIZA) if a.get("stare") == "gata" else None
		if not audio and d.get("tip_serviciu") not in TV_STYPES:
			text = None
			if a.get("stare") == "citeste":
				text = _t(TEXTE[DATE]) + u"\n" + _t(T_SE_ANALIZEAZA)
			elif a.get("stare") == "gata" and a.get("feluri"):
				text = _t(T_DATE_STIUT) % a["feluri"]
			return _verdict(DATE, d, text=text, fapta=F_ANALIZA, fapta_text=fapta_text,
				detaliu=_detaliu(_t(D_TIP_SERVICIU) % _tip_serviciu_text(d.get("tip_serviciu"))))
		text = _t(TEXTE[FORMAT])
		if audio:
			text = text + u" " + _t(T_DOAR_SUNET)
		if a.get("stare") == "citeste":
			text = text + u"\n" + _t(T_SE_ANALIZEAZA)
		detaliu = _detaliu(a["codec"]) if a.get("codec") else _detaliu(_t(DETALII[FORMAT]))
		return _verdict(FORMAT, d, text=text, fapta=F_ANALIZA, fapta_text=fapta_text, detaliu=detaliu)
	furnizor = _curat(d.get("furnizor") or u"", 60)
	pid = (d.get('analiza') or {}).get('diagnostic_pid') or {}
	if pid.get('stare') in ('pid_lipsa', 'video_lipsa', 'video_prezent') and pid.get('text'):
		return _verdict(FARA_IMAGINE, d, text=pid['text'], fapta=F_ANALIZA,
			fapta_text=_t(T_ARATA_ANALIZA), detaliu=_detaliu(_t(D_PISTA_FARA_IMAGINE) % d['video_pid']))
	if d.get("criptat"):
		fapta = None
		if d.get("icam_fara_modul"):
			text, fapta = _t(d["icam_fara_modul"]), F_MODULE
		elif d.get("acces") == "ecm_refuzat":
			text = _t(T_ACCES_REFUZAT)
		elif d.get("acces") == "ecm_expirat":
			text = _t(T_ACCES_EXPIRAT)
		elif d.get("acces") == "found":
			text = _t(T_CHEIE_PRIMITA)
		elif (d.get("ecm") or -1) > 0:
			text = _t(T_CRIPTAT_ECM)
		else:
			text = _t(T_ACCES_NECONFIRMAT if "acces" in d else TEXTE[CRIPTAT])
		v = _verdict(CRIPTAT, d, text=text, fapta=fapta, etichete=_etichete_criptare(d),
			detaliu=_detaliu(_caid_text(d.get("caids")), (_t(D_FURNIZOR) % furnizor) if furnizor else u""))
		# decryption steps (Components/HdsPasiDecriptare.py), only with their setting on: live rows under message
		if d.get("pasi"):
			v["pasi"] = list(d["pasi"])
		return v
	return _verdict(FARA_IMAGINE, d, fapta=F_ANALIZA,
		detaliu=_detaliu(_t(D_PISTA_FARA_IMAGINE) % d["video_pid"]))


def numai_sunet(d):
	"""True when TV channel in snapshot `d` has no video track, but has audio (see header)."""
	if not d or d.get("radio") or d.get("pauza") or d.get("pip") or d.get("imagine") is True:
		return False
	if d.get("flux_gst"):
		if (d.get("piste_audio") or 0) <= 0:
			return False
		n = d.get("piste_video")
		if n is not None and n >= 0:
			return n == 0
		if d.get("fara_marime"):
			# gstplayer (ServiceApp) does not report image size for live streams: its absence does not mean there is no image
			return False
		return not d.get("codec_video") and (d.get("secunde") or 0.0) >= PRAG_SUNET_FLUX
	if not d.get("pmt") or d.get("video_necunoscut"):
		return False
	if (d.get("video_pid") or -1) > 0 or (d.get("audio_pid") or -1) <= 0:
		return False
	# stream analysis found a video track the decoder does not recognize: remains "unknown format"
	return not (d.get("analiza") or {}).get("codec")


def _format_numit(d, analiza=True):
	"""FORMAT verdict with format name, when PMT is read, has no video track the decoder recognizes, and
	kernel named one it does not recognize (d["video_necunoscut"]: {"codec", "detail"}, from
	HdsAnalizaFlux.video_necunoscut_din_nucleu). Does not wait for PRAG_IMAGINE: it is known from PMT that the
	image will not come. `analiza` = "Analyze stream" action (DVB channels only: analysis reads tuner demux)."""
	vn = d.get("video_necunoscut")
	if not vn or not vn.get("codec") or not d.get("pmt") or (d.get("video_pid") or -1) > 0:
		return None
	nume = _curat(vn["codec"], 40)
	text = _t(T_FORMAT_NUMIT) % nume
	if (d.get("audio_pid") or -1) > 0:
		text = text + u" " + _t(T_DOAR_SUNET)
	a = d.get("analiza") or {}
	fapta_text = _t(T_ARATA_ANALIZA) if a.get("stare") == "gata" else None
	return _verdict(FORMAT, d, text=text, titlu=_t(T_FORMAT_TITLU) % nume, fapta=F_ANALIZA if analiza else None,
		fapta_text=fapta_text if analiza else None, detaliu=_detaliu(vn.get("detaliu") or u""))


def _sid_in_sdt(info=None):
	try:
		from enigma import iServiceInformation
		if info is None:
			# The short ZapError popup has no snapshot. Read the current service
			# synchronously, just like the other tuning error diagnostics.
			import NavigationInstance
			info = NavigationInstance.instance.getCurrentService().info()
		return info is not None and info.getInfo(iServiceInformation.sHdsSidInSdt) == 1
	except (ImportError, AttributeError, TypeError, RuntimeError):
		return False


def _verificaBuchete(d, urmaritor=None):
	"""Check loaded DVB positions only on a failed satellite service, never on a healthy zap."""
	if not d or d.get("fel") != "s" or d.get("imagine") is True or d.get("rezerva") or d.get("rotor"):
		return
	if d.get("eroare") not in (E_ACORDARE, E_CONFIGURARE) and d.get("stare_tuner") != "FAILED":
		return
	try:
		from Components.NimManager import nimmanager
		from Components.Converter import HdsCommon as C
		from enigma import eDVBDB
		# Refresh on a new service and periodically for list imports.
		# Tuner settings can change independently and are checked each time.
		acum = _monoton()
		memorie = getattr(urmaritor, "_satelitiBuchete", None)
		if not memorie or memorie[0] != d.get("ref") or acum >= memorie[1]:
			memorie = (d.get("ref"), acum + 30, eDVBDB.getInstance().hdsSatelitiBuchete())
			if urmaritor is not None:
				urmaritor._satelitiBuchete = memorie
		setati = nimmanager.getConfiguredSats()
		lipsa = next((p for p in memorie[2] if p not in setati), None)
		if lipsa is None:
			return
		if len(setati) == 1:
			text = _t(N_("În buchete ai canale de pe %s, dar tunerele sunt setate doar pe %s.")) % (
				C.orbital(lipsa), C.orbital(next(iter(setati))))
		else:
			text = _t(N_("În buchete ai canale de pe %s. Niciun tuner nu e setat pentru acest satelit.")) % C.orbital(lipsa)
		cale = (_t(N_("Meniu")), _t(N_("Orientarea și setarea antenei")), _t(N_("Setări tuner")))
		d["avertisment_buchete"] = text + "\n" + " > ".join(cale)
	except (ImportError, AttributeError, TypeError, RuntimeError):
		# During startup or a partial upgrade the native database may not yet be available.
		return


def _alt_flux_pat(info=None):
	"""Compare live and listed TSIDs on the same service, including short error popups."""
	try:
		from enigma import iServiceInformation as I
		if info is None:
			import NavigationInstance
			info = NavigationInstance.instance.getCurrentService().info()
		primit = info.getInfo(I.sHdsPatTsid)
		if 0 < primit <= 0xffff:
			cerut = info.getInfo(I.sTSID)
			if 0 < cerut <= 0xffff and primit != cerut:
				return primit, cerut
	except (ImportError, AttributeError, TypeError, RuntimeError):
		pass
	return None


def verdict_eroare(eroare, fel="s", canal=u""):
	"""Verdict for a tuning error (E_*), without snapshot: for error windows, when on-screen message
	is off; `canal` is the name of the rendered service (top row of window). None for unknown error."""
	if eroare not in (E_FARA_TUNER, E_CONFIGURARE, E_FARA_PAT, E_FARA_SID, E_FARA_PMT, E_ACORDARE):
		return None
	d = {"fel": fel if fel in FEL_DVB else "s", "eroare": eroare, "secunde": PRAG_SEMNAL, "lock": -1, "canal": canal or u""}
	if eroare == E_FARA_SID:
		d["sid_in_sdt"] = _sid_in_sdt()
	_verificaBuchete(d)
	if eroare in (E_CONFIGURARE, E_FARA_TUNER):
		# FAL1612K: fel_din_info says "s" when lamedb has no transponder for the terrestrial reference
		f = fara_tuner_tip(_refRedata())
		if f:
			d["fel"], d["fara_tuner_tip"] = f["fel"], f
			return analizeaza(d)
	if eroare == E_FARA_SID and d["fel"] == "s":
		d["alt_flux_pat"] = _alt_flux_pat()
	if eroare == E_CONFIGURARE and d["fel"] == "s":
		# like on-screen message (snapshot): satellite caught only with USALS motor and antenna location not established says
		# "Antenna location not established" (OK = choose location), not "Tuner not set" (Quad 4K Pro with motor)
		d["loc_nestabilit"] = loc_nestabilit(_refRedata())
		d["sub_orizont"] = sub_orizont(_refRedata())
		d["multistream_fara_tuner"] = multistream_fara_tuner(_refRedata())
	if eroare == E_FARA_PAT:
		d["t2_criptat"] = t2_releu_criptat(_refRedata())
		d["t2_porneste"] = t2_releu_porneste(_refRedata())
	return analizeaza(d)


STAT_T2 = "/tmp/hdst2mi-stat.json"      # T2 binary statistics (Hds/DabT2/t2/bin/t2mi_decap.c, -j)
# states of binary's HTTP input where no session 8001 has arrived yet (h_nume from t2mi_decap.c)
STARI_T2_INAINTE = ("asteapta_client", "conectare", "astept_date", "pauza", "limita")


def canal_t2(ref, piste):
	"""Only private data streams with a confirmed T2-MI PID can identify a carrier."""
	piduri = set()
	for pista in piste.split(","):
		try:
			pid, tip = (int(x, 16) for x in pista.split(":")[:2])
		except ValueError:
			continue
		if tip == 6:
			piduri.add(pid)
	if piduri:
		try:
			from Hds.DabT2.imagine import controlor_t2
			return controlor_t2().canal_din_buchet_t2(ref, piduri)
		except Exception as e:
			print("[HdsEcranNegru] T2-MI: %s" % e)
	return None


def _este_releu_t2(ref):
	try:
		s = ref.toString() if hasattr(ref, "toString") else str(ref or "")
	except Exception:
		return False
	return "127.0.0.1%3a8889/t2/" in s or "127.0.0.1:8889/t2/" in s


def t2_releu_porneste(ref, cale=STAT_T2, proc="/proc"):
	"""DVB-T2 channel from satellite via local relay, and T2 binary (live) has not yet opened any session
	8001 on carrier and received no bytes: waiting for client, pause, connection limit, or server response.
	-> seconds until connection (pauza_ramasa_ms rounded up; 0 = unknown) or None (other case: no relay, session
	already open, data arrived, file missing or broken). Measured on Octagon (OC2): after DVB-T2 search
	via satellite, binary started at zap stays in limit (4-connection window full) up to 50 s, and eventNoPAT comes
	after ~10 s."""
	if not _este_releu_t2(ref):
		return None
	import json
	try:
		with open(cale) as f:
			st = json.loads(f.read(65536))
		if str(st.get("http_stare")) not in STARI_T2_INAINTE:
			return None
		if int(st.get("sesiuni_8001") or 0) or int(st.get("octeti_intrare") or 0) or st.get("antet_200") is True:
			return None
		pid = int(st.get("pid") or 0)
		if pid <= 0 or not os.path.exists(os.path.join(proc, str(pid))):
			return None
		ms = int(st.get("pauza_ramasa_ms") or 0)
	except Exception:
		return None
	return max(0, (ms + 999) // 1000)


def t2_releu_criptat(ref):
	"""True when service is a DVB-T2 channel from satellite rendered via local relay (http://127.0.0.1:8889/t2/...) and
	T2 binary receives stream only encrypted, with nothing output (Hds/DabT2/pornire.flux_criptat). Without relay
	running (module not loaded), other service, or error: False. Doesn't matter: T2 controller is already loaded when playing."""
	try:
		s = ref.toString() if hasattr(ref, "toString") else str(ref or "")
	except Exception:
		return False
	if "127.0.0.1%3a8889/t2/" not in s and "127.0.0.1:8889/t2/" not in s:
		return False
	import sys
	pornire = sys.modules.get("Hds.DabT2.pornire")
	try:
		return bool(pornire is not None and pornire.flux_criptat())
	except Exception:
		return False


def _refRedata():
	"""Reference of currently rendered service (for error windows, which receive only info), or None."""
	try:
		import NavigationInstance
		return NavigationInstance.instance.getCurrentlyPlayingServiceReference()
	except Exception:
		return None


def nume_din_info(info):
	"""Service name from iServiceInformation, without control characters, or "" when unreadable."""
	try:
		return _curat(info.getName() if info is not None else u"")
	except Exception:
		return u""


FEL_DUPA_TUNER = {"DVB-S": "s", "DVB-S2": "s", "DVB-C": "c", "DVB-T": "t", "DVB-T2": "t", "ATSC": "a"}


def fel_din_info(info):
	"""Reception type ("s", "c", "t", "a") from service transponder data, or "s" if unknown."""
	try:
		from enigma import iServiceInformation
		d = info.getInfoObject(iServiceInformation.sTransponderData) if info else None
		return FEL_DUPA_TUNER.get(str((d or {}).get("tuner_type", "")).upper(), "s")
	except Exception:
		return "s"


def text_fereastra(v):
	"""Error window text (when on-screen message is off): simple phrase, then technical detail."""
	if not v:
		return u""
	parti = [v.get("text") or u""]
	if v.get("detaliu"):
		parti.append(v["detaliu"])
	return u"\n\n".join(p for p in parti if p)


def _eveniment_acordat():
	"""eDVBServicePMTHandler.eventTuned (successful tuning), or None without enigma2."""
	try:
		from enigma import eDVBServicePMTHandler as P
		return getattr(P, "eventTuned", None)
	except Exception:
		return None


def eroare_acordare(stare_dvb):
	"""Error name (E_*) for sDVBState value, or None; constants come from enigma2 on first call."""
	tabel = _tabel_erori()
	return tabel.get(stare_dvb) if tabel else None


_TABEL = {"erori": None, "program": None}


def _tabel_erori():
	if _TABEL["erori"] is None:
		tabel = {}
		try:
			from enigma import eDVBServicePMTHandler as P
			for nume, cod in NUME_EVENIMENTE:
				val = getattr(P, nume, None)
				if val is not None:
					tabel[val] = cod
			_TABEL["program"] = getattr(P, "eventNewProgramInfo", None)
		except Exception:
			tabel = {}
		_TABEL["erori"] = tabel
	return _TABEL["erori"]


# ---------------------------------------------------------------- rescan on channel transponder

# field from eDVBFrontendParameters* <- key from transponder data (sTransponderData / getTransponderData:
# frequency in kHz, symbol rate in symbols per second, as in lamedb); mandatory keys are first.
CAMPURI_TP = {
	"s": (("frequency", "frequency"), ("symbol_rate", "symbol_rate"), ("polarisation", "polarization"),
		("orbital_position", "orbital_position"), ("fec", "fec_inner"), ("inversion", "inversion"), ("system", "system"),
		("modulation", "modulation"), ("rolloff", "rolloff"), ("pilot", "pilot")),
	"c": (("frequency", "frequency"), ("symbol_rate", "symbol_rate"), ("modulation", "modulation"),
		("fec_inner", "fec_inner"), ("inversion", "inversion")),
}
OBLIGATORII_TP = {"s": 4, "c": 2}


def parametri_transponder(tp, fel, clasa=None):
	"""Parameters for ServiceScan of the channel transponder (satellite or cable), or None when data is missing. `clasa`
	is provided in tests; otherwise eDVBFrontendParametersSatellite / Cable from enigma2."""
	campuri = CAMPURI_TP.get(fel)
	if not campuri or not isinstance(tp, dict):
		return None
	if clasa is None:
		try:
			import enigma
			clasa = enigma.eDVBFrontendParametersSatellite if fel == "s" else enigma.eDVBFrontendParametersCable
		except (ImportError, AttributeError):
			return None
	parm = clasa()
	for i, (camp, cheie) in enumerate(campuri):
		try:
			v = int(tp.get(cheie))
		except (TypeError, ValueError):
			if i < OBLIGATORII_TP[fel]:
				return None
			continue
		if i < 2 and v <= 0:
			return None
		setattr(parm, camp, v)
	return parm


# ---------------------------------------------------------------- decoder frames (HiSilicon)

HISI_DIR = "/proc/hisi/msp"
if os.path.isfile("/usr/bin/hds-spiderx4k") and not os.path.isdir(HISI_DIR):
	# Spider X 4K: the same files, one folder higher; without them a channel with a good picture was reported as having none (29.12.2026)
	HISI_DIR = "/proc/msp"
HISI_VDEC = HISI_DIR + "/vdec%02d"
_HISI = {"are": None}


def hisilicon():
	"""True on receivers with HiSilicon decoder showing status in /proc/hisi/msp (read once)."""
	if _HISI["are"] is None:
		try:
			_HISI["are"] = os.path.isdir(HISI_DIR)
		except Exception:
			_HISI["are"] = False
	return _HISI["are"]


def cadre_din_text(text):
	"""(run, frames) from the text of a /proc/hisi/msp/vdecNN: "Work State: RUN" and the OK number from the
	"AcquireFrame(Try/OK)" row after "VFMW->VPSS" (frames exited from decoder), or None when the text does not contain them."""
	if not text:
		return None
	i = text.find("VFMW->VPSS")
	if i < 0:
		return None
	j = text.find("AcquireFrame", i)
	if j < 0:
		return None
	sfarsit = text.find("\n", j)
	rand = text[j:sfarsit if sfarsit > 0 else len(text)]
	try:
		valoare = rand.split(":", 1)[1].strip()
		ok = int(valoare.split("/")[1].strip())
	except (IndexError, ValueError):
		return None
	k = text.find("Work State")
	ruleaza = True
	if k >= 0:
		sf = text.find("\n", k)
		ruleaza = "RUN" in text[k:sf if sf > 0 else len(text)]
	return ruleaza, ok


def cadre_hisilicon(citeste=None):
	"""Frames exited from video decoders (sum of vdec00 and vdec01), or None when they cannot be read (files missing or read thread
	busy: after an internet stream, the driver may hold the read until the player closes). A stopped decoder keeps its counter in the
	sum (PRN, measured on receiver: at zap, the decoder goes RUN 1 -> STOP 1 -> RUN 1; without it, the sum was 1 -> 0 -> 1, and 0 -> 1 looked like a
	new frame and the VUZ black background would hide on a channel without signal); it does not increase, so it
	brings no new frames. Previously, unread gave 0, i.e., "no image", and "No image" appeared over a channel with
	a good image. Without read (on receiver): both files in a single request to the background thread (_read_vdec_direct)."""
	if citeste is None:
		citeste = (_procFundal(_citeste_vdec_direct, HISI_DIR) or {}).get
	total = 0
	gasit = False
	for n in (0, 1):
		rez = cadre_din_text(citeste(HISI_VDEC % n))
		if rez is None:
			continue
		gasit = True
		total += rez[1]
	if not gasit:
		return None
	return total


def _procFundal(functie, *argumente):
	# driver files (/proc/msp, /proc/hisi), read from the main thread: via background thread
	# (Components/HdsProcFundal.py); without module (PC tests), directly.
	try:
		from Components import HdsProcFundal
	except Exception:
		return functie(*argumente)
	return HdsProcFundal.citestePeriodic(functie, *argumente)


def _citeste_proc_direct(cale):
	try:
		with open(cale, "rb") as f:
			return f.read(8192).decode("latin-1")
	except (IOError, OSError):
		return None


def _citeste_proc(cale):
	"""Like _read_proc_direct; driver files (/proc/msp, /proc/hisi) are read on the background thread."""
	return _procFundal(_citeste_proc_direct, cale)


def _citeste_vdec_direct(dosar):
	"""{HISI_VDEC % n: text} for vdec00 and vdec01 from folder, only those that exist. Runs on background thread: a
	single request at the tracker step instead of two (on Octagon SF8008, under normal load, a newly started and awaited
	thread costs ~1,6 ms, reading it vdec00 ~0,8 ms; vdec01 appears only with picture-in-picture, and without it the
	second thread was started in vain at each step). Keys are paths from HISI_VDEC,
	so cadre_hisilicon searches them the same as before."""
	rez = {}
	for n in (0, 1):
		cale = os.path.join(dosar, "vdec%02d" % n)
		if not os.path.exists(cale):
			continue
		text = _citeste_proc_direct(cale)
		if text is not None:
			rez[HISI_VDEC % n] = text
	return rez


# ---------------------------------------------------------------- setting and status for web

_STARE = {"verdict": None, "vizibil": False, "la": 0.0, "legatura": None}


def pornit():
	"""On-screen message is on (setting; default yes)."""
	try:
		from Components.config import config
		return bool(config.usage.hds_ecran_negru.value)
	except (ImportError, AttributeError, KeyError):
		return True


def analiza_automata():
	"""Stream analysis starts automatically when "Data service" / "unknown format" appears (setting; default
	no: raw demux reading is done only at user request)."""
	try:
		from Components.config import config
		return config.usage.hds_analiza_flux.value == ANALIZA_AUTOMAT
	except (ImportError, AttributeError, KeyError):
		return False


def analiza_pentru(sref):
	"""What stream analysis knows about service `sref` (Components/HdsAnalizaFlux.pentru_verdict), or None."""
	if not sref:
		return None
	try:
		from Components import HdsAnalizaFlux
		return HdsAnalizaFlux.pentru_verdict(sref)
	except Exception as e:
		print("[HdsEcranNegru] analiza fluxului: %s" % e)
		return None


def video_necunoscut_din(text):
	"""Unknown video track named by the kernel (text of iServiceInformation.sPisteNecunoscute), or None."""
	if not text:
		return None
	try:
		from Components import HdsAnalizaFlux
		return HdsAnalizaFlux.video_necunoscut_din_nucleu(text)
	except Exception as e:
		print("[HdsEcranNegru] pistele necunoscute: %s" % e)
		return None


def initConfig():
	"""config.usage.hds_ecran_negru, config.usage.hds_analiza_flux and SystemInfo["HdsEcranNegru"] (rows from
	setup.xml). Can be called multiple times."""
	try:
		from Components.config import config, ConfigYesNo
		try:
			config.usage.hds_ecran_negru
		except (KeyError, AttributeError):
			# ConfigSubsection raises KeyError (not AttributeError) for a missing key, so hasattr does not work.
			config.usage.hds_ecran_negru = ConfigYesNo(default=True)
	except Exception as e:
		print("[HdsEcranNegru] setarea: %s" % e)
	try:
		from Components.config import config, ConfigSelection
		try:
			config.usage.hds_analiza_flux
		except (KeyError, AttributeError):
			# texts remain untranslated: setting is done at boot, before the language is active, and ConfigSelection and the
			# web page translate them upon display.
			config.usage.hds_analiza_flux = ConfigSelection(default=ANALIZA_OK, choices=list(ALEGERI_ANALIZA))
	except Exception as e:
		print("[HdsEcranNegru] setarea analizei: %s" % e)
	# decryption steps under the encrypted channel message (setup.xml, next to the rows above), disabled by default.
	try:
		from Components import HdsPasiDecriptare
		HdsPasiDecriptare.initConfig()
	except Exception as e:
		print("[HdsEcranNegru] setarea pasilor decriptarii: %s" % e)
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsEcranNegru"] = True
	except Exception:
		pass


def pune_stare(verdict, vizibil):
	_STARE["verdict"] = verdict
	_STARE["vizibil"] = bool(vizibil)
	_STARE["la"] = time.time()


def pune_legatura(leg):
	"""New link (or none): the old verdict says nothing until its first snapshot."""
	_STARE["legatura"] = leg
	_STARE["verdict"] = None
	_STARE["vizibil"] = False


def ultima_stare():
	"""What the TV knows now: {"verdict": dict | None, "visible": bool, "on": bool, "watched": bool}."""
	leg = _STARE["legatura"]
	if leg is not None:
		try:
			leg.actualizeazaAcum()
		except Exception as e:
			print("[HdsEcranNegru] web: %s" % e)
	return {"verdict": _STARE["verdict"], "vizibil": _STARE["vizibil"], "pornit": pornit(), "urmarit": leg is not None}


class FereastraEroareVie(object):
	"""Short NoPAT window: reuses the TV tracker and its background reads."""

	def __init__(self, session, verdict, secunde=5, hdsSursa=None):
		self._hdsInchis = False
		self._hdsTimeoutPornit = False
		self._hdsInchidereAmanata = False
		self._hdsBaraSeInchide = False
		self.hdsSursa = hdsSursa
		super(FereastraEroareVie, self).__init__(session, verdict, secunde)
		from enigma import eTimer
		self._hdsCeas = eTimer()
		self._hdsCeas.callback.append(self._hdsTic)
		self.onClose.append(self._hdsOpreste)
		callbacks = getattr(hdsSursa[0].infobar, "onClose", None)
		if callbacks is None:
			self.close()
		else:
			callbacks.append(self._hdsInchideCuBara)

	def _porneste(self):
		# Returning from another dialog does not extend the initial deadline.
		if not getattr(self, "_hdsInchis", True) and not self._hdsTimeoutPornit:
			self._hdsTimeoutPornit = True
			super(FereastraEroareVie, self)._porneste()
			# onExecBegin runs before execing=True; we read at the first tick.
			self._hdsCeas.start(1000, True)

	def _hdsTic(self):
		if getattr(self, "_hdsInchis", True):
			return
		try:
			leg, ref = self.hdsSursa
			if _STARE["legatura"] is not leg or leg._refRedata() != ref:
				self.close()
				return
			# Same update as in web, without another tracker or direct driver reads.
			leg.actualizeazaAcum()
			if getattr(self, "_hdsInchis", True):
				return
			if _STARE["legatura"] is not leg or leg._refRedata() != ref:
				self.close()
				return
			v = leg.verdict
			if v is None:
				# Radio and other services without a verdict keep the short error.
				if leg.primesteVerdict():
					self.close()
					return
			else:
				v = dict(v, fapta=None)
				if v != self.verdict:
					self.verdict = v
					self.pune(v)
		except Exception as e:
			# Read failed: we keep the previous error and the initial deadline.
			print("[HdsEcranNegru] actualizarea ferestrei: %s: %s" % (type(e).__name__, e))
		if not getattr(self, "_hdsInchis", True):
			self._hdsCeas.start(1000, True)

	def _hdsOpreste(self):
		if getattr(self, "_hdsInchis", True):
			return
		self._hdsInchis = True
		self._hdsCeas.stop()
		self._hdsCeas.callback.remove(self._hdsTic)
		if self.ceas is not None:
			self.ceas.stop()
			self.ceas.callback.remove(self.close)
		leg, _ref = self.hdsSursa
		callbacks = getattr(leg.infobar, "onClose", [])
		# Screen.doClose traverses the list directly: we do not move the next function over the row.
		if not self._hdsBaraSeInchide and self._hdsInchideCuBara in callbacks:
			callbacks.remove(self._hdsInchideCuBara)
		self.hdsSursa = None

	def _hdsInchideCuBara(self):
		if not getattr(self, "_hdsInchis", True):
			self._hdsBaraSeInchide = True
			self.close()

	def close(self, *args):
		if not getattr(self, "_hdsInchis", True):
			# Screen.close can postpone closing until the next execBegin.
			self._hdsInchidereAmanata = not getattr(self, "execing", True)
			self._hdsOpreste()
		elif not (getattr(self, "_hdsInchidereAmanata", False) and getattr(self, "execing", False)):
			return
		if getattr(self, "execing", True):
			self._hdsInchidereAmanata = False
		super(FereastraEroareVie, self).close(*args)


def fapta_web(fapta):
	"""Action requested from web on TV: (HTTP code, message). Only the current verdict action or "hide"."""
	leg = _STARE["legatura"]
	if leg is None:
		return 409, _t("Mesajul de pe televizor nu e pornit pe acest receptor.")
	return leg.faptaDinWeb(fapta)


# ---------------------------------------------------------------- tracker (on receiver)

# PTS was seen moving on this receiver in the current boot: only then is the PTS counter a reliable measure.
_PTS = {"dovedit": False}


class CadreDinPts(object):
	"""Prefer a working decoder counter, falling back to PTS. Both pollers share one sequence."""

	def __init__(self, citeste, frames=None):
		self.citeste = citeste
		self.frames = frames
		self.n = 0
		self.proven = False
		self.dinNou()

	def dinNou(self):
		"""Retain driver capability across zaps, but never compare samples from different channels."""
		self.ultim = None
		self.last_frame = None
		self.rises = 0

	def __call__(self):
		if self.frames is None:
			return self._pts()
		count = self.frames()
		if type(count) is not int or count < 0:
			self.last_frame = None
			self.rises = 0
			return self._pts()
		# Some drivers return a permanent zero even for working channels.
		advanced = self.last_frame is not None and count > self.last_frame
		self.last_frame = count
		if not self.proven:
			self.rises = self.rises + 1 if advanced else 0
			if self.rises < 2:
				return self._pts()
			self.proven = True
		self.ultim = None
		self.disponibil = True
		if advanced:
			self.n += 1
		return self.n

	def _pts(self):
		v = self.citeste()
		self.disponibil = type(v) is int and v >= 0
		if type(v) is not int or v < -2:
			return None
		if v >= 0:
			if self.ultim is not None and v != self.ultim:
				self.n += 1
				_PTS["dovedit"] = True
			self.ultim = v
		return self.n if _PTS["dovedit"] else None


_DM900_PTS = {"are": None}


def dm900_pts():
	if _DM900_PTS["are"] is None:
		_DM900_PTS["are"] = (_citeste_proc_direct("/proc/stb/info/model") or "").strip().lower() == "dm900"
	return _DM900_PTS["are"]


def pts_dm900_din_text(text):
	"""First hexadecimal field is video PTS; STC and difference can advance without frames."""
	if not text:
		return None
	try:
		v = text.strip().split("-", 1)[0].strip()
		if not v or len(v) > 16 or any(c not in "0123456789abcdefABCDEF" for c in v):
			return None
		return int(v, 16)
	except (TypeError, ValueError, AttributeError):
		return None


class CadreDinPtsDm900(CadreDinPts):
	"""DM900 video counter read in background, including zero before the first decoded frame."""
	def __call__(self):
		v = pts_dm900_din_text(_citeste_proc("/proc/stb/vmpeg/0/pts"))
		self.disponibil = bool(v)
		if v is None:
			return None
		if v == 0:
			self.ultim = None
		else:
			if self.ultim is not None and v != self.ultim:
				self.n += 1
			self.ultim = v
		return self.n


def _monoton():
	try:
		return time.monotonic()
	except AttributeError:
		return time.time()


class _Sursa(object):
	"""What HdsCommon.Reader expects from a source: service and reference."""

	def __init__(self, service, ref):
		self.service = service
		self.serviceref = ref


def _ultimulEcm(ref, caids, perechi, start, acum):
	"""Read a bounded local snapshot. A CAID alone cannot identify the service."""
	import re
	import stat
	from Components import HdsEcm
	def deschide(cale, flags):
		return os.open(cale, flags | getattr(os, "O_NONBLOCK", 0))

	with open(HdsEcm.FISIER, "rb", opener=deschide) as f:
		st = os.fstat(f.fileno())
		if not stat.S_ISREG(st.st_mode) or not max(start, acum - 15) <= st.st_mtime <= acum:
			return ""
		raw = f.read(HdsEcm.MAXIM + 1)
		if len(raw) != st.st_size or len(raw) > HdsEcm.MAXIM or os.fstat(f.fileno()).st_mtime_ns != st.st_mtime_ns:
			return ""
	text = raw.decode("utf-8", "replace")
	date = HdsEcm.desface(text)
	caid = date.get("caid")
	if caid not in caids:
		return ""
	sid = int(ref.split(":")[3], 16)
	sids = re.findall(r"(?im)^[ \t]*(?:sid|srvid|service id)[ \t]*:[ \t]*([^\r\n]*)", text)
	if sids and any(int(s.strip(), 16) != sid for s in sids):
		return ""
	pids = [p for c, p in perechi if c == caid and 0 < p < 0x1FFF]
	if not sids and not pids:
		return ""
	if pids and (not sids or "pid" in date) and date.get("pid") not in pids:
		return ""
	# Never forward an address, a raw line or a control word.
	readers = [line for line in text.splitlines() if line.partition(":")[0].strip().lower() == "reader"]
	if len(readers) != 1:
		return ""
	reader = HdsEcm.eticheta_cititor(readers[0])
	if not re.fullmatch(r"[\w .+-]{1,30}", reader):
		return ""
	return "ECM %04X la %s cititor=%s" % (caid, time.strftime("%H:%M:%SZ", time.gmtime(st.st_mtime)), reader)


def _scrieInghet(ref, caids, perechi, start, acum, durata):
	"""Run off the GUI thread. The log timestamp and the last moving sample are UTC."""
	from Components import HdsJurnal
	ecm = ""
	if caids:
		try:
			ecm = _ultimulEcm(ref, caids, perechi, start, acum)
		except (OSError, ValueError, IndexError, ImportError):
			pass
	ora = time.strftime("%H:%M:%SZ", time.gmtime(acum - durata))
	HdsJurnal.avert("zap", "decodor", "imagine inghetata de la %s (%.1f s fara cadre noi), %s" %
		(ora, durata, ecm or "ECM necunoscut"), HdsJurnal.canalDinReferinta(ref))


def poate_relua_fta(service, ref):
	"""PTS stuck after zap: local TV, free-to-air program confirmed and LOCK
	read now. Normal picture may skip signal on video size reception."""
	from Components.Converter import HdsCommon as C
	from enigma import iFrontendInformation
	r = C.Reader(_Sursa(service, ref), None)
	if (r.kind() not in FEL_DVB or r.is_dab() or r.acces_acum() != "fta" or C._service_caids(r)
			or not 0 < r.geti("sVideoPID") < 0x1fff or eroare_acordare(r.geti("sDVBState"))):
		return False
	fe = service.frontendInfo()
	return fe is not None and fe.getFrontendInfo(iFrontendInformation.lockState) == 1


class Urmaritor(object):
	"""Collects snapshot and gives verdict via `schimbat(verdict)`; eTimer runs only as long as there is something to track."""

	def __init__(self, session, schimbat, infobar=None, ceas=None, cadre=None, fond=None):
		self.session = session
		self.schimbat = schimbat
		self.infobar = infobar
		self.ceas = ceas or _monoton
		self.cadre = cadre if cadre is not None else (cadre_hisilicon if hisilicon() else
			(CadreDinPtsDm900(self._citestePts) if dm900_pts() else CadreDinPts(self._citestePts, self._citesteCadre if CONTOR_CADRE else None)))
		# black background: background(state) at each step, with state "black" / "wait" / None (stareFond)
		self.fond = fond
		self.stare_fond = None
		# measure from the last image(): the counter said something (not the event or height).
		self.sigur = False
		self.pornit_la = self.ceas()
		self._ca_probe = self._ca_attempt = None
		self._ca_next = 0.0
		self._progres = self._inghet = None
		self.zapuri_fara_imagine = 0
		self.zap_numarat = False
		self.cadre_prev = None
		self.cadre_la = -1.0
		self.video_ev = False
		self.format_ev = False
		# Keep the last full reading across zaps to distinguish a held picture.
		self.ultima_inaltime = None
		# service stopped (evEnd): first snapshot with service restarts the count, and when the same channel
		# starts again without laStart
		self.oprit = False
		self.verdict = None
		self.pas = 0
		self.timer = None
		# PRF0212C: DVB channel of the last full snapshot with image coming reliably (frame counter), and how many beats have been
		# made since then only with the counter (_fastStep).
		self._rapid = None
		self._rapid_n = 0
		# RPA0612A (AS560, JAKITAKI, H9S SE with a single tuner): reference of the channel whose last evTuneFailed came with
		# eventNoResources (tuner held on another transponder by a recording or an 8001 stream). Status is read at the moment
		# of the event (servicedvb sets sDVBState just before evTuneFailed); in subsequent snapshots (guarded retry restarts
		# the service, program from cache) sDVBState no longer said "no resources", and the screen showed the conditional
		# access verdict, although hds-zap.log correctly wrote "no resources". Forgotten at evTunedIn and at another channel.
		self.fara_tuner = None
		self._sonda = None

	# ---- service events (InfoBarGenerics)

	def _dinNou(self, acum):
		self._satelitiBuchete = None
		self._opresteSonda()
		# A skipped zap breaks the streak. Timer ticks and web refreshes are not zaps.
		if not self.zap_numarat:
			self.zapuri_fara_imagine = 0
		self.zap_numarat = False
		try:
			from Components.HdsProcFundal import invalideazaPeriodic
			invalideazaPeriodic(__name__)
		except ImportError:
			pass
		self._rapid = None
		self.pornit_la = acum
		self._ca_probe = self._ca_attempt = None
		self._ca_next = 0.0
		self._progres = self._inghet = None
		self.cadre_prev = None
		self.cadre_la = -1.0
		self.video_ev = False
		self.format_ev = False
		self.oprit = False
		dinNou = getattr(self.cadre, "dinNou", None)
		if dinNou is not None:
			dinNou()

	def laStart(self):
		self.fara_tuner = None
		self._dinNou(self.ceas())
		_cam_start()
		self._planifica(500)

	def _stareDvb(self):
		"""sDVBState of the service currently played, or None."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service.info() if service is not None else None
			return info.getInfo(iServiceInformation.sDVBState) if info is not None else None
		except Exception:
			return None

	def laEveniment(self, nume):
		self._rapid = None
		if nume in ("evEnd", "evTunedIn"):
			self._opresteSonda()
		if nume == "evTuneFailed":
			self.fara_tuner = self._refRedata() if eroare_acordare(self._stareDvb()) == E_FARA_TUNER else None
		elif nume == "evTunedIn":
			self.fara_tuner = None
		if nume == "evVideoSizeChanged":
			self.video_ev = True
		elif nume in ("evVideoFramerateChanged", "evVideoProgressiveChanged"):
			# Some drivers report only cadence or scan mode on a same-size zap.
			self.format_ev = True
		elif nume == "evEnd":
			self.oprit = True
			self._planifica(300)
			return
		self._planifica(200)

	def acum(self):
		self._rapid = None
		self._planifica(0)

	def opreste(self):
		self._opresteSonda()
		self._rapid = None
		if self.timer is not None:
			self.timer.stop()

	def _planifica(self, ms):
		if self.timer is None:
			try:
				from enigma import eTimer
			except ImportError:
				return
			self.timer = eTimer()
			self.timer.callback.append(self._pas)
		self.pas = ms
		self.timer.start(max(0, int(ms)), True)

	def _refRedata(self):
		try:
			ref = self.session.nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None else None
		except Exception:
			return None

	def _pasRapid(self):
		"""PRF0212C: as long as the image of a DVB channel comes reliably (frame counter increases) and nothing has
		happened since the last full snapshot (no service event, same channel), the beat reads only the counter: verdict
		remains None, background None and tracking at PAS_IMAGINE_MS, exactly what the full snapshot would have given
		(analyze() looks at nothing else when image comes on DVB). At every RAPID_MAX beats, or when the counter stops
		increasing, a full snapshot. On .129 the full snapshot was ~9% of the main thread at rest. -> True if
		the beat was made here."""
		if self._rapid is None or self._rapid_n >= RAPID_MAX or self.oprit:
			return False
		if _pasiPornite():
			# decryption steps (setting on) are noted from the full snapshot, at every beat, as before.
			return False
		if self._refRedata() != self._rapid:
			return False
		vine, _negru = self.imagine(self.ceas(), 0)
		if vine is not True or not self.sigur:
			return False
		self._rapid_n += 1
		self.stare_fond = None
		if self.fond is not None:
			try:
				self.fond(None)
			except Exception as e:
				print("[HdsEcranNegru] fondul: %s: %s" % (type(e).__name__, e))
		self._planifica(PAS_IMAGINE_MS)
		return True

	def _retryLive(self, ref, d):
		"""Confirm a sustained stall after motion, on the monitored live service only."""
		previous, self._ca_probe = self._ca_probe, None
		if (not ref or d.get("ref") != ref or d.get("fel") not in FEL_DVB or not self.sigur
				or self.cadre_la < self.pornit_la or self._ca_attempt == self.cadre_la
				or d.get("imagine") is not False or not d.get("criptat") or not d.get("pmt")
				or not 0 < (d.get("video_pid") or 0) < 0x1fff or d.get("radio") or d.get("pauza")
				or d.get("pip") or d.get("eroare") or d.get("rotor") or d.get("reincercare_serviciu")
				or semnal_prins(d.get("lock"), d.get("stare_tuner")) is not True):
			return
		now = self.ceas()
		if now < self._ca_next or self._refRedata() != ref:
			return
		pts = self._citestePts()
		if not pts or pts < 0:
			return
		from Components import HdsSoftCsa
		ca = HdsSoftCsa.serviciu(ref)
		age = now - self.cadre_la
		if not ca.get("conexiune") or ca.get("capmt_varsta_ms", -1) < age * 1000:
			return
		sample = (ref, ca["conexiune"], d["video_pid"], self.cadre_la, pts)
		self._ca_probe = (sample, now)
		if age < 5 or not previous or previous[0] != sample or not 0.8 <= now - previous[1] <= 2.5:
			return
		# Some hardware modules report access only through the service log.
		# Neither a reply before the freeze nor a global ECM file is evidence.
		ms, caid = ca.get("ecm_varsta_ms", -1), ca.get("caid")
		if ms < 0:
			from Components import HdsDiagnosticAcces
			c = HdsDiagnosticAcces.stare(ref).get("corelare_video", {})
			if c.get("ecm") != "found":
				return
			ms, caid = c.get("ecm_varsta_ms", -1), c.get("caid")
		if not 0 <= ms < min(6000, age * 1000) or caid not in d.get("caids", ()):
			return
		from enigma import eHdsAccesEvents
		retry = getattr(eHdsAccesEvents.getInstance(), "retryLive", None)
		if retry:
			self._ca_attempt, self._ca_next = self.cadre_la, now + 60
			retry(ref, pts)

	def _pas(self):
		if self._pasRapid():
			return
		self._rapid = None
		ref = self._refRedata()
		try:
			v, urmarit, vine = self.calculeaza()
		except Exception as e:
			self._ca_probe = None
			print("[HdsEcranNegru] %s: %s" % (type(e).__name__, e))
			v, urmarit, vine = None, False, False
		d = getattr(self, "_ultima", None) or {}
		if urmarit and not vine:
			try:
				self._retryLive(ref, d)
			except Exception as e:
				print("[HdsEcranNegru] live CA: %s" % type(e).__name__)
		if (v is None and urmarit and vine and self.sigur and ref is not None and d.get("fel") in FEL_DVB
				and not d.get("radio") and not d.get("nimic") and not d.get("flux_dvb") and not d.get("flux_gst")):
			self._rapid = ref
			self._rapid_n = 0
		if v != self.verdict:
			self.verdict = v
			try:
				self.schimbat(v)
			except Exception as e:
				print("[HdsEcranNegru] fereastra: %s: %s" % (type(e).__name__, e))
		if self.fond is not None:
			try:
				self.fond(self.stare_fond if urmarit else None)
			except Exception as e:
				print("[HdsEcranNegru] fondul: %s: %s" % (type(e).__name__, e))
		if urmarit:
			self._planifica(PAS_IMAGINE_MS if (vine and v is None) else PAS_ASTEPTARE_MS)

	def calculeaza(self):
		"""(verdict, still tracking, image coming)."""
		self.sigur = False
		d = self.fotografie()
		_verificaBuchete(d, self)
		try:
			self._verificaInghet(d)
		except Exception as e:
			# A diagnostic failure must not stop the existing screen monitor.
			print("[HdsEcranNegru] frame monitor: %s" % type(e).__name__)
		self._ultima = d
		v = analizeaza(d)
		if self._posibilBlocajVideo(d, v):
			if v["cod"] == CRIPTAT:
				# Keep access details and actions when decryption may explain the symptom.
				v["text"] += " " + _t(TEXTE[DECODOR_VIDEO])
			else:
				v = _verdict(DECODOR_VIDEO, d)
		if v is not None and v.get("cod") in (FARA_TUNER, TUNER_NESETAT, MULTISTREAM_FARA_TUNER):
			# TRD1212A: no local tuner can receive the channel: it searches for network tuners itself (a question, Yes/No/Don't ask again).
			try:
				from Components import HdsTunerCautaRetea
				HdsTunerCautaRetea.laVerdict(self.session, v, d)
			except Exception as e:
				print("[HdsEcranNegru] cautarea tunerelor din retea: %s: %s" % (type(e).__name__, e))
		self.stare_fond = self.stareFond(d)
		urmarit = not d.get("nimic") and not d.get("radio") and (d.get("fel") in FEL_DVB or bool(d.get("flux_dvb")))
		if d.get("flux_gst") and not d.get("nimic"):
			# stream via GStreamer: as long as image does not come, at most URMARIRE_FLUX_S without verdict (events start it again)
			urmarit = d.get("imagine") is not True and (v is not None or (d.get("secunde") or 0.0) < URMARIRE_FLUX_S)
		return v, urmarit, d.get("imagine") is True

	# ---- image

	def _verificaInghet(self, d):
		"""Only a previously moving live decoder can freeze. Never retune it."""
		ref = d.get("ref")
		if (not self.sigur or not ref or d.get("fel") not in FEL_DVB or d.get("radio") or d.get("pip")
				or d.get("pauza") or d.get("flux_dvb") or d.get("flux_gst") or d.get("eroare")
				or (d.get("video_pid") or 0) <= 0 or _in_standby()):
			self._progres = self._inghet = None
			return
		if self._progres is None:
			return
		if self._inghet is not None:
			if self._progres > self._inghet:
				from Components import HdsJurnal
				HdsJurnal.info("zap", "decodor", "imagine reluata dupa %.1f s" % (self._progres - self._inghet))
				self._inghet = None
			return
		durata = d.get("negru_de") or 0
		if durata < PRAG_INGHET:
			return
		service = self.session.nav.getCurrentService()
		ts = service and service.timeshift()
		if not service or (ts and ts.isTimeshiftActive()) or self._refRedata() != ref:
			self._progres = None
			return
		import threading
		acum = time.time()
		caids = tuple(d.get("caids") or ()) if d.get("criptat") else ()
		args = (ref, caids, tuple(d.get("caidpids") or ()), acum - d["secunde"], acum, durata)
		threading.Thread(target=_scrieInghet, args=args, name="hds-inghet", daemon=True).start()
		self._inghet = self._progres

	def imagine(self, acum, inaltime, crypted=False):
		"""Return picture activity and seconds stalled. Mark only counter-based results as reliable."""
		self.sigur = False
		if self.cadre is not None:
			n = self.cadre()
			# A quick poll passes a dummy height. Only compare full readings.
			if type(self.cadre) is CadreDinPts and self._rapid is None:
				if inaltime > 0 and self.ultima_inaltime is not None and inaltime != self.ultima_inaltime:
					self.format_ev = True
				self.ultima_inaltime = inaltime
			if n is not None:
				# A missing PTS is not evidence that the previous frame is still displayed.
				valid = getattr(self.cadre, "disponibil", True)
				if self.cadre_prev is not None and n > self.cadre_prev:
					self.cadre_la = acum
					self._progres = acum
				if not valid or self.cadre_prev is None or n < self.cadre_prev:
					self._progres = self._inghet = None
				self.cadre_prev = n
				vazut = self.cadre_la >= self.pornit_la
				# PTS support is learned across services. Before the first advance
				# on this service, accept a fresh format but not a held height.
				# Dedicated counters (including DM900) keep their own rules.
				if not vazut and type(self.cadre) is CadreDinPts and self.format_ev:
					return True, 0.0
				# On encrypted DVB a size event can describe the old picture even after a successful tune.
				if not vazut and self.video_ev and not isinstance(self.cadre, CadreDinPtsDm900) and not (
						crypted and isinstance(self.cadre, CadreDinPts)):
					return True, 0.0
				self.sigur = True
				baza = self.cadre_la if vazut else self.pornit_la
				return (vazut and acum - self.cadre_la < PRAG_CADRE), max(0.0, acum - baza)
		self._progres = self._inghet = None
		vazut = self.video_ev or self.format_ev or inaltime > 0
		return vazut, (0.0 if vazut else max(0.0, acum - self.pornit_la))

	def cadreNoi(self):
		"""Check for recent progress without rebuilding the service snapshot."""
		if self.cadre is None:
			return None
		n = self.cadre()
		if n is None:
			return None
		if self.cadre_prev is not None and n > self.cadre_prev:
			self.cadre_la = self.ceas()
		self.cadre_prev = n
		return self.cadre_la >= self.pornit_la and self.ceas() - self.cadre_la < PRAG_CADRE

	def stareFond(self, d):
		"""Show, keep or hide the background. Uncertain readings only permit a short grace period."""
		if not d or d.get("nimic") or d.get("radio") or d.get("pauza") or d.get("pip") or d.get("fel") not in FEL_DVB:
			return None
		if self.cadre_la >= self.pornit_la:
			# A brief burst of PTS at tune time must not exempt a frozen encrypted channel forever.
			if not d.get("criptat") or (d.get("negru_de") or 0.0) < PRAG_IMAGINE:
				return None
		# A failed tune without a program has no decoder to count frames on.
		# Cover the retained frame with the OSD until the service recovers.
		if d.get("eroare") and d.get("pmt") is False and d.get("imagine") is False and not self.video_ev:
			return "negru"
		if not self.sigur:
			return "nestiut"
		return "negru" if (d.get("secunde") or 0.0) >= PRAG_FOND else "asteapta"

	def _posibilBlocajVideo(self, d, v):
		"""Count live TV zaps, never repeated samples of one service."""
		if v and v["cod"] in (FARA_IMAGINE, CRIPTAT) and d.get("lock") == 1 and d.get("xres_invalid"):
			if not self.zap_numarat:
				self.zap_numarat = True
				self.zapuri_fara_imagine += 1
				if self.zapuri_fara_imagine == 3:
					from Components import HdsJurnal
					HdsJurnal.avert("caderi", "zap", "3 zap-uri consecutive cu LOCK, PTS video neconfirmat "
						"si xres=ffffffff, posibil blocaj al decodorului video")
			return self.zapuri_fara_imagine >= 3
		# Late frames or loss of lock break the streak. Ignore the gap between services.
		if self.zap_numarat and not d.get("nimic"):
			self.zapuri_fara_imagine = 0
			self.zap_numarat = False
		return False

	def _citesteCadre(self):
		return self._citestePts(INFO_CADRE)

	def _citestePts(self, camp=INFO_PTS):
		"""Read the current video PTS or its watchdog verdict, if supported."""
		try:
			from enigma import iServiceInformation
			service = self.session.nav.getCurrentService()
			info = service.info() if service is not None else None
			if info is None:
				return None
			return info.getInfo(iServiceInformation.sUser + camp)
		except Exception:
			return None

	def inPauza(self):
		ib = self.infobar
		if ib is None:
			return False
		if getattr(getattr(ib, "hdsIntarziere", None), "stare", "") == "aduna":
			return True		# the picture waits for its translation (Components/HdsImagineIntarziata.py); the seek state stays "play"
		stare = getattr(ib, "seekstate", None)
		joc = getattr(ib, "SEEK_STATE_PLAY", None)
		return stare is not None and joc is not None and stare != joc

	# ---- fotografia

	def _opresteSonda(self):
		if self._sonda is not None:
			self._sonda.anulat.set()
			self._sonda = None

	def _transportZap(self, d, info, tp, C):
		if (d.get("eroare") != E_FARA_SID or d.get("rotor") or d.get("rezerva") or d.get("imagine") is True
				or d.get("pip") or d.get("pauza") or semnal_prins(d["lock"], d["stare_tuner"]) is not True):
			self._opresteSonda()
			return None
		try:
			from enigma import iServiceInformation
			demux = info.getInfoObject(iServiceInformation.sHdsZapDemux)
			if not demux or min(demux) < 0:
				self._opresteSonda()
				return None
			cheie = (demux, d["ref"], C.ival(tp, "frequency"), C.ival(tp, "polarization"), C.ival(tp, "symbol_rate"))
			if self._sonda is None or self._sonda.cheie != cheie:
				self._opresteSonda()
				self._sonda = _SondaZap(cheie)
			d["verifica_zap"] = not self._sonda.gata
			return self._sonda.rezultat
		except (AttributeError, ImportError, RuntimeError, TypeError, ValueError):
			self._opresteSonda()
			return None

	def fotografie(self):
		acum = self.ceas()
		nav = self.session.nav
		service = nav.getCurrentService()
		ref = nav.getCurrentlyPlayingServiceReference()
		if service is None or ref is None:
			_pasi_uita()
			if _in_standby():
				# in standby there is nothing to explain (neither on TV nor in web).
				return {"nimic": True, "blocat": False, "canal": u""}
			blocat, nume = _blocat_parinti(self.infobar)
			return {"nimic": True, "blocat": blocat, "canal": nume}
		if self.oprit:
			self._dinNou(acum)
		from Components.Converter import HdsCommon as C
		r = C.Reader(_Sursa(service, ref), None)
		sref = r.sref() or ref.toString()
		pr = C.parse_ref(sref)
		d = {"ref": sref, "tip_serviciu": pr["stype"], "fel": r.kind(), "secunde": acum - self.pornit_la,
			"pauza": self.inPauza(), "pip": bool(getattr(self.session, "pipshown", False))}
		if not d["fel"]:
			# FAL1612K: a terrestrial / cable reference whose transponder is not in lamedb (list copied from another
			# receiver) has no transponder data, hence no kind; without it nothing explained the black screen
			d["fel"] = fel_nativ(sref) or d["fel"]
		d["radio"] = pr["stype"] in RADIO_STYPES or r.is_dab() or _radio_vizibil()
		if not d["radio"] and d["fel"] == FEL_FLUX:
			# an internet radio station (audio address, as in the bar: HdsInfo._radio_calc), and with the radio screen off.
			try:
				d["radio"] = bool(C.is_audio_url(r.ref().get("path") or u""))
			except Exception:
				pass
		info = r.info()
		d["canal"] = _curat(info.getName() if info is not None else u"")
		# A relay can appear as either the original DVB service or a type 1 HTTP stream.
		if info is not None and r.ref().get("type") == 1 and not d["radio"]:
			try:
				from enigma import iServiceInformation
				d["releu_fara_cheie"] = info.getInfo(iServiceInformation.sUser + 42) == -5
			except (AttributeError, ImportError, TypeError):
				pass
		from Components import HdsTunerRezerva
		d["rezerva"] = HdsTunerRezerva.diagnostic(ref, service)
		if d["fel"] == FEL_FLUX and not d["radio"] and r.ref().get("type") == 1:
			# IP stream played via servicedvb (type 1; 4097 and others go through GStreamer, with their messages from
			# HdsFilmRedare): only as much as needed for the named format (PMT read, tracks, kernel text) and
			# image, so that tracking slows down to PAS_IMAGINE_MS when the image comes.
			d["flux_dvb"] = True
			_pasi_uita()
			d["imagine"], d["negru_de"] = self.imagine(acum, r.geti("sVideoHeight"))
			eroare_acordare(r.geti("sDVBState"))
			program = _TABEL["program"]
			d["pmt"] = (program is not None and r.geti("sDVBState") == program) or r.geti("sIsCrypted") in (0, 1)
			d["video_pid"] = r.geti("sVideoPID")
			d["audio_pid"] = r.geti("sAudioPID")
			if d["video_pid"] is None or d["video_pid"] <= 0:
				d["video_necunoscut"] = video_necunoscut_din(r.gets("sPisteNecunoscute"))
			return d
		if d["fel"] == FEL_FLUX and not d["radio"]:
			# stream via GStreamer (4097, 5001, 5002): only as much as needed for "audio only", without tuner and without PMT.
			d["flux_gst"] = True
			_pasi_uita()
			inaltime = r.geti("sVideoHeight")
			vazut = self.video_ev or inaltime > 0
			d["imagine"], d["negru_de"] = vazut, (0.0 if vazut else max(0.0, acum - self.pornit_la))
			d["piste_video"] = _piste_video(info)
			d["piste_audio"] = _piste_audio(service)
			d["codec_video"] = bool(r.gets("sTagVideoCodec"))
			d["fara_marime"] = player_fara_marime(r.ref().get("type"))
			return d
		if d["radio"] or d["fel"] not in FEL_DVB:
			_pasi_uita()
			return d
		d["furnizor"] = r.gets("sProvider")
		stare_dvb = r.geti("sDVBState")
		d["eroare"] = eroare_acordare(stare_dvb)
		if d["eroare"] == E_FARA_SID:
			d["sid_in_sdt"] = _sid_in_sdt(info)
		if d["eroare"] == E_FARA_SID and d["fel"] == "s":
			d["alt_flux_pat"] = _alt_flux_pat(info)
		if d["eroare"] is None and self.fara_tuner is not None and self.fara_tuner == ref.toString() and \
				stare_dvb != _eveniment_acordat():
			# RPA0612A: the tuner was not free at the last tuning of this channel and has not been tuned since (evTunedIn).
			d["eroare"] = E_FARA_TUNER
		paza = getattr(nav, "hdsReincercareAcordare", None)
		d["reincercare_serviciu"] = bool(paza is not None and paza.asteptare_s)
		if d["eroare"] == E_FARA_PAT:
			d["t2_criptat"] = t2_releu_criptat(sref)
			d["t2_porneste"] = t2_releu_porneste(sref)
		if d["fel"] in ("t", "c"):
			d["fara_tuner_tip"] = fara_tuner_tip(sref)
		if d["eroare"] == E_CONFIGURARE and d["fel"] == "s":
			d["loc_nestabilit"] = loc_nestabilit(sref)
			d["sub_orizont"] = sub_orizont(sref)
			d["multistream_fara_tuner"] = multistream_fara_tuner(sref, r.tp())
		program = _TABEL["program"]
		d["pmt"] = (program is not None and stare_dvb == program) or r.geti("sIsCrypted") in (0, 1)
		d["video_pid"] = r.geti("sVideoPID")
		d["audio_pid"] = r.geti("sAudioPID")
		d["caids"] = C._service_caids(r)
		d["criptat"] = r.crypted()
		if d["criptat"]:
			d["caidpids"] = r.caidpids()
			d["sisteme"] = [g[0] for g in C.group_caids(d["caids"])]
			d["ecm"] = C.ecm_active(r)
			d["icam_fara_modul"] = _icam_fara_modul(ref, d["caids"])
		# image first: when it comes, analyze() does not look at the signal, so the tuner status is not requested (on Vu+ each
		# read is an ioctl on I2C, with the main thread blocked for the duration; watchdog runs at 2 s while the user watches TV).
		d["imagine"], d["negru_de"] = self.imagine(acum, r.geti("sVideoHeight"), d["criptat"])
		if d["pauza"] and self.cadre_la >= self.pornit_la:
			# a pause is not time without a picture: the first reading after it would say so, before the new frames are counted
			self.cadre_la = acum
		# A size event or cached height is not a decoded frame. Override that fallback
		# only with both the native timeout and a fresh invalid width for this zap.
		if (self.cadre_la < self.pornit_la and d["secunde"] >= PRAG_IMAGINE and not d["eroare"]
				and not d["pip"] and not d["pauza"] and self._citestePts(INFO_PTS_NECONFIRMAT) == 1):
			xres = _citeste_proc("/proc/stb/vmpeg/0/xres")
			if (xres or "").strip().lower() in ("ffffffff", "0xffffffff"):
				d["xres_invalid"] = True
				d["imagine"], d["negru_de"] = False, d["secunde"]
		if d["imagine"] is True:
			d["lock"], d["nivel"], d["calitate"], d["stare_tuner"] = -1, -1, -1, u""
		else:
			fe = C.frontend_status(service, sref, ("lock", "power", "quality")) or {}
			d["lock"] = fe.get("lock", -1)
			d["nivel"] = C.percent16(fe.get("power", -1))
			d["calitate"] = C.percent16(fe.get("quality", -1))
			d["stare_tuner"] = C.tuner_state(service, sref)
			d["reincercare_acordare"] = C.tuner_reincercare(service, sref)
		tp = r.tp()
		d["tp_text"] = C.tp_line(tp, d["fel"], True)
		d["tp_cautare"] = bool(tp) and C.ival(tp, "frequency") > 0
		numar = C.fe_number(r)
		d["tuner"] = u"%c" % (65 + numar) if 0 <= numar <= 25 else u""
		if d["fel"] == "s":
			d["rotor"] = C.rotor_position()[1] and not readucere_in_curs()
			if d["rotor"]:
				poz = C.ival(tp, "orbital_position")
				d["rotor_spre"] = C.sat_full(poz) if poz >= 0 else u""
				d["rotor_plecare_nestiuta"] = plecare_nestiuta()
			d["tp_nu_emite"] = transponder_nu_emite()
			d["semnal_slab"] = semnal_slab_reincerc()
			d["transport_zap"] = self._transportZap(d, info, tp, C)
			d["alt_satelit"] = _alt_satelit(d, tp, C, acum)
		if d["eroare"] == E_FARA_TUNER:
			d["inregistrari"] = _inregistrari(nav)
		if d["eroare"] == E_FARA_SID and d.get("lock") == 1 and not d.get("rotor"):
			d["geaman"] = _geaman(sref, d["canal"])
		if d["video_pid"] is None or d["video_pid"] <= 0:
			d["analiza"] = analiza_pentru(sref)
			d["piste_necunoscute"] = r.gets("sPisteNecunoscute")
			d["video_necunoscut"] = video_necunoscut_din(d["piste_necunoscute"])
		if (d["criptat"] and not d["imagine"] and d["negru_de"] >= PRAG_IMAGINE
				and not d["icam_fara_modul"] and not d["eroare"] and not d["pauza"] and not d["pip"]):
			d["acces"] = _stare_acces(ref)
		# Include optional details only when enabled.
		pasi = _pasi_noteaza(r, C, d, self.pornit_la, acum)
		if pasi:
			d["pasi"] = pasi
		return d


def _geaman(sref, canal):
	"""FAH1612Q: the live twin of a channel missing from the PAT on several zaps (Components/HdsCanaleMutate.py), or None."""
	try:
		from Components import HdsCanaleMutate as M
		return M.propunere(sref, canal, M.nume_din_lista)
	except Exception as e:
		print("[HdsEcranNegru] intrarea veche: %s: %s" % (type(e).__name__, e))
		return None


def plecare_nestiuta():
	"""True when the motor moving now has a known target and unknown departure (sec.cpp: curRotorPos = -1, after
	startup, after flash or after a forgotten position; hdsRotorFromOrbital, same source as Components/HdsMotorStare.py)."""
	try:
		from enigma import eDVBSatelliteEquipmentControl
		sec = eDVBSatelliteEquipmentControl.getInstance()
		slot = int(sec.hdsRotorMovingSlot())
		return slot >= 0 and int(sec.hdsRotorFromOrbital(slot)) < 0 and int(sec.hdsRotorToOrbital(slot)) >= 0
	except Exception:
		return False


def readucere_in_curs():
	"""True while the antenna return move is running after signal loss (Components/HdsMotorStare.readucereInCurs):
	message remains No signal, as until then."""
	import sys
	m = sys.modules.get("Components.HdsMotorStare")
	f = getattr(m, "readucereInCurs", None) if m is not None else None
	try:
		return bool(f()) if f is not None else False
	except Exception:
		return False


def semnal_slab_reincerc():
	"""True when the antenna is proven at its place and the receiver is only retuning (Components/HdsMotorPozitie.semnalSlab,
	MOT1); without import."""
	import sys
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "semnalSlab", None) if m is not None else None
	try:
		return bool(f()) if f is not None else False
	except Exception:
		return False


def transponder_nu_emite():
	"""Read the locked reference, if any, without loading motor support."""
	import sys
	m = sys.modules.get("Components.HdsMotorPozitie")
	f = getattr(m, "transponderNuEmite", None) if m is not None else None
	try:
		return f() if f is not None else u""
	except Exception:
		return u""


# ---------------------------------------------------------------- antenna on another
# satellite AS26 (remote assistance, GigaBlue UHD Quad 4K Pro): tuner A set correctly on 42,0E caught two
# frequencies (12207 H and 12245 H, SNR 55-57 %), but streams didn't have channels from list (eventNoPATEntry), and others didn't
# have carrier: antenna from jack A was on another satellite. Screen said "Station no longer broadcasts on this frequency" and
# "No signal", so user had no way of knowing. A single transponder with SID not found doesn't prove station move; two or more
# different transponders of the same satellite, on the same tuner, caught with streams without channels from list, in
# STRAIN_S seconds and without any image on that satellite meanwhile, show antenna (or cable) on another satellite. Then
# SID not found message and no signal message for that satellite's channels on that tuner say this. Verdict code remains the
# old one (POST_MUTAT, FARA_SEMNAL): DVB-I backup (Components/HdsDvbIRezerva.py) and web use it unchanged; fact moves to
# tuner settings, because a transponder search with antenna on another satellite would put foreign channels in the list.
STRAIN_S = 15 * 60      # how long a transponder caught with a foreign stream is remembered.
STRAIN_MIN = 2          # from how many different transponders it is said that the antenna is on another satellite.
MAX_STRAINE_DETALIU = 3
POLARIZARI = (u"H", u"V", u"L", u"R")   # eDVBFrontendParametersSatellite.Polarisation_*
_STRAINE = {}           # (orbital, tuner) -> {transponder key: (moment, transponder text)}


def flux_strain_noteaza(orbital, tuner, cheie, text, acum):
	"""Transponder `cheie` of satellite `orbital`, on tuner `tuner`, was caught with a stream without the requested channel."""
	_STRAINE.setdefault((orbital, tuner or u""), {})[cheie] = (acum, text or u"")


def flux_strain_uita(orbital):
	"""An image on the `orbital` satellite: the antenna is at its place, so nothing noted for it matters anymore."""
	for k in [k for k in _STRAINE if k[0] == orbital]:
		del _STRAINE[k]


def flux_strain(orbital, tuner, acum):
	"""Texts of foreign transponders of the satellite on tuner, oldest first, when there are at least STRAIN_MIN in the
	last STRAIN_S seconds; otherwise empty list."""
	tp = _STRAINE.get((orbital, tuner or u""))
	if not tp:
		return []
	for cheie in [c for c, (t, _x) in tp.items() if acum - t > STRAIN_S or acum < t]:
		del tp[cheie]
	if len(tp) < STRAIN_MIN:
		return []
	return [x for _t0, x in sorted(tp.values())]


class _SondaZap:
	"""Read only the current demux. A cancelled worker cannot publish into another zap."""
	def __init__(self, cheie):
		from threading import Event, Thread
		self.cheie = cheie
		self.anulat = Event()
		self.rezultat = None
		self.gata = False
		Thread(target=self._citeste, name="HdsZapDVB", daemon=True).start()

	def _citeste(self):
		try:
			from Components import HdsAsistentaFlux as F
			if self.anulat.is_set():
				return
			(adaptor, demux), ref, frecventa, pol, rata = self.cheie
			rez = F.citeste(F.SursaDemux(demux, adaptor=adaptor), termen=3.0, anulat=self.anulat.is_set, acordat=True)
			if not self.anulat.is_set():
				self.rezultat = F.transport_zap(rez, ref, frecventa, pol, rata)
		except Exception as e:
			print("[HdsZapDVB] %s: %s" % (type(e).__name__, e))
		finally:
			self.gata = True


def _alt_satelit(d, tp, C, acum):
	"""{"sat", "tuner", "tp"} when the tuner's antenna seems to be on another satellite (see above), otherwise None. Notes the snapshot."""
	if d.get("fel") != "s" or not tp:
		return None
	poz = C.ival(tp, "orbital_position")
	if poz < 0:
		return None
	if d.get("imagine") is True or d.get("sid_in_sdt"):
		flux_strain_uita(poz)
		return None
	tuner = d.get("tuner") or u""
	if (d.get("eroare") == E_FARA_SID and not d.get("verifica_zap") and (d.get("secunde") or 0) >= PRAG_SEMNAL and not d.get("rotor")
			and semnal_prins(d.get("lock", -1), d.get("stare_tuner")) is True):
		date = d.get("transport_zap")
		if date:
			prins = date["pozitie"]
			if date["primit"] == date["cerut"] or prins == poz:
				_STRAINE.pop((poz, tuner), None)
				return None
			return {"sat": C.orbital(poz), "prins": C.orbital(prins) if prins is not None else None,
				"tuner": tuner, "transport": date}
		frecventa = C.ival(tp, "frequency")
		if frecventa > 0:
			mhz, pol = int(round(frecventa / 1000.0)), C.ival(tp, "polarization")
			text = u"%d %s" % (mhz, POLARIZARI[pol]) if 0 <= pol < len(POLARIZARI) else u"%d" % mhz
			flux_strain_noteaza(poz, tuner, "%d:%d" % (mhz, pol), text, acum)
	straine = flux_strain(poz, tuner, acum)
	if not straine:
		return None
	return {"sat": C.sat_full(poz), "tuner": tuner, "tp": straine}


def _verdict_alt_satelit(cod, d, bare=False):
	a = d["alt_satelit"]
	tuner = _curat(a.get("tuner") or u"A", 4)
	sat = _curat(a.get("sat") or u"", 60)
	if a.get("transport"):
		date = a["transport"]
		text = _t(T_SAT_PRIMIT) % (a["prins"], sat) if a["prins"] else _t(T_SAT_NECUNOSCUT)
		return _verdict(cod, d, text=text, titlu=_t(T_ALT_SAT_TITLU) if a["prins"] else None, fapta=F_TUNER,
			detaliu=_detaliu(_t(D_SAT_PRIMIT) % (date["primit"] + date["cerut"])))
	tp = u", ".join(_curat(x, 48) for x in (a.get("tp") or [])[:MAX_STRAINE_DETALIU])
	return _verdict(cod, d, text=_t(T_ALT_SAT) % (tuner, sat, tuner), titlu=_t(T_ALT_SAT_TITLU), fapta=F_TUNER,
		detaliu=_detaliu(_t(D_ALT_SAT) % (tuner, tp)), bare=bare)


def loc_nestabilit(sref):
	"""True when the channel's satellite is caught only with USALS motor and the antenna location is not established: kernel does
	not have the satellite (NimManager.SecConfigure), so tuning fails like a misconfiguration (eventMisconfiguration)."""
	try:
		from Components import HdsLocul
		orbital = HdsLocul.orbitalDinReferinta(sref)
		return orbital is not None and HdsLocul.blocatDeLoc(orbital)
	except Exception as e:
		print("[HdsEcranNegru] locul antenei: %s" % e)
		return False


def sub_orizont(sref):
	"""True when the channel's satellite is caught only with USALS motor and is below the horizon from the established antenna location:
	kernel does not have the satellite (NimManager.SecConfigure, hdsSubOrizont), so tuning fails like a misconfiguration."""
	try:
		from Components import HdsLocul
		orbital = HdsLocul.orbitalDinReferinta(sref)
		return orbital is not None and HdsLocul.blocatDeOrizont(orbital)
	except Exception as e:
		print("[HdsEcranNegru] satelitul sub orizont: %s" % e)
		return False


ISI_MAX = 255


def _int(v, implicit):
	try:
		return int(v)
	except (TypeError, ValueError):
		return implicit


def cere_tuner_multistream(tp):
	"""True when the transponder (data from lamedb: is_id, pls_mode, pls_code) needs a tuner that chooses the stream: a
	stream 1..255, or a chosen PLS sequence. Stream 0 with default sequence (tail ":0:0:1" written by lists made on other
	images) does not require such a thing. Same rule as the kernel (lib/dvb/hdsmultistream.h, cereTunerMultistream)."""
	if not isinstance(tp, dict):
		return False
	isi = _int(tp.get("is_id"), -1)
	if not 0 <= isi <= ISI_MAX:
		isi = -1
	mod, cod = _int(tp.get("pls_mode"), 1) & 3, _int(tp.get("pls_code"), 0) & 0x3FFFF
	if mod == 0:
		implicit = cod in (0, 1)
	elif mod in (1, 2):
		implicit = cod == 0
	else:
		implicit = False
	if isi == -1:
		return not implicit
	return not (isi == 0 and implicit)


def _text_flux(tp):
	"""stream 5, "stream 0, PLS Gold 8", "PLS Root 262141": what the transponder requests, for technical detail."""
	parti = []
	isi = _int(tp.get("is_id"), -1)
	if 0 <= isi <= ISI_MAX:
		parti.append(u"flux %d" % isi)
	mod, cod = _int(tp.get("pls_mode"), 1) & 3, _int(tp.get("pls_code"), 0) & 0x3FFFF
	if not ((mod == 0 and cod in (0, 1)) or (mod in (1, 2) and cod == 0)):
		parti.append(u"PLS %s %d" % ({0: u"Root", 1: u"Gold", 2: u"Combo"}.get(mod, u"?"), cod))
	return u", ".join(parti)


def _tp_din_referinta(sref):
	"""Transponder data from lamedb for reference (without tuner: eStaticServiceDVBInformation), or {}."""
	try:
		from enigma import eServiceCenter, iServiceInformation
		info = eServiceCenter.getInstance().info(sref)
		tp = info.getInfoObject(sref, iServiceInformation.sTransponderData) if info else None
		return tp if isinstance(tp, dict) else {}
	except Exception:
		return {}


def multistream_fara_tuner(sref, tp=None, nim=None):
	"""On wrong configuration (eventMisconfiguration) on satellite: {"stream", "tuners", "alt_tuner"} when channel satellite
	is set on at least one tuner, transponder requests a tuner that chooses the stream and none of the tuners set on
	satellite has multistream (lib/dvb/frontend.cpp, isCompatibleWith, rejects it); "alt_tuner" = receiver has a tuner
	with multistream, not set on satellite. Otherwise None (message remains "Tuner not set for this channel")."""
	try:
		from Components import HdsLocul
		orbital = HdsLocul.orbitalDinReferinta(sref)
		if orbital is None:
			return None
		if not tp:
			tp = _tp_din_referinta(sref)
		if not cere_tuner_multistream(tp):
			return None
		if nim is None:
			from Components.NimManager import nimmanager as nim
		setate = nim.getNimListForSat(orbital)
		if not setate:
			return None
		if any(nim.nim_slots[s].isMultistream() for s in setate):
			return None
		alt = any(t.isMultistream() for t in nim.nim_slots if t.slot not in setate)
		litere = u", ".join(u"%c" % (65 + s) if 0 <= s <= 25 else u"%d" % s for s in setate)
		return {"flux": _text_flux(tp), "tunere": litere, "alt_tuner": bool(alt)}
	except Exception as e:
		print("[HdsEcranNegru] multistream fara tuner: %s" % e)
		return None


# FAL1612K: native terrestrial / cable references and the tuner types that can receive them
SPATIU_FEL = {0xEEEE: "t", 0xFFFF: "c"}
TIPURI_TUNER_FEL = {"t": ("DVB-T", "DVB-T2"), "c": ("DVB-C",)}
NUME_FEL_REF = {"t": u"DVB-T/T2", "c": u"DVB-C"}
# the bouquet the satellite twin comes from (Hds/DabT2/profil.T2.nume_buchet, buchete.NUME_BUCHET_ABERTIS)
LISTA_PERECHE = {"userbouquet.hds_t2.tv": N_("DVB-T2 din satelit"), "userbouquet.hds_abertis.tv": u"Abertis 30\u00b0W"}


def fel_nativ(sref):
	""""t" / "c" for a native terrestrial / cable DVB reference (type 1, namespace 0xEEEExxxx / 0xFFFFxxxx, no stream
	path), else None. Our "DVB-T2 from satellite" channels use the 0xEEEE namespace too (Hds/DabT2/bouquets.NS_T2), but
	they carry the relay address in the path, so they are not native and never get this verdict."""
	try:
		s = sref.toString() if hasattr(sref, "toString") else (sref if isinstance(sref, str) else str(sref or ""))
		parti = s.split(":")
		if len(parti) < 10 or parti[0] != "1":
			return None
		if int(parti[1], 16) & 0x47:     # markers and directories
			return None
		if len(parti) > 10 and parti[10].strip():
			return None
		return SPATIU_FEL.get((int(parti[6], 16) >> 16) & 0xFFFF)
	except (ValueError, TypeError, AttributeError):
		return None


def _tipuri_tunere(nim):
	tipuri = []
	for t in getattr(nim, "nim_slots", []) or []:
		try:
			if t.isEmpty():
				continue
		except Exception:
			pass
		tip = getattr(t, "type", None)
		if tip and tip not in tipuri:
			tipuri.append(tip)
	return tipuri


def fara_tuner_tip(sref, nim=None, director=None):
	"""{"fel", "tunere", "pereche", "pereche_nume", "pereche_lista"} when `sref` is a native terrestrial / cable reference and the receiver
	has no tuner of that kind at all (a slot that can do it but is not set keeps the "tuner not set" verdict); otherwise
	None. "pereche" = our satellite reference carrying the same programme (Hds/DabT2/buchete.pereche_satelit), or None."""
	fel = fel_nativ(sref)
	if fel is None:
		return None
	try:
		if nim is None:
			from Components.NimManager import nimmanager as nim
		if any(nim.hasNimType(tip) for tip in TIPURI_TUNER_FEL[fel]):
			return None
		rez = {"fel": fel, "tunere": u", ".join(_tipuri_tunere(nim)), "pereche": None, "pereche_nume": u"",
			"pereche_lista": u""}
	except Exception as e:
		print("[HdsEcranNegru] tipul tunerelor: %s" % e)
		return None
	if fel == "t":
		try:
			s = sref.toString() if hasattr(sref, "toString") else str(sref)
			parti = s.split(":")
			from Hds.DabT2 import buchete
			p = buchete.pereche_satelit(int(parti[3], 16), int(parti[4], 16), int(parti[5], 16), director=director)
			if p is not None:
				rez["pereche"], rez["pereche_nume"] = p[0], p[1] or u""
				rez["pereche_lista"] = _t(LISTA_PERECHE.get(p[2], u"")) if len(p) > 2 else u""
		except Exception as e:
			print("[HdsEcranNegru] perechea din satelit: %s" % e)
	return rez


def _verdict_fara_tuner_tip(d, f):
	"""Verdict FARA_TUNER_TIP for the fotografie `d` and the result `f` of fara_tuner_tip."""
	cablu = f.get("fel") == "c"
	text = _t(T_FARA_TUNER_CABLU) if cablu else _t(TEXTE[FARA_TUNER_TIP])
	titlu = _t(T_FARA_TUNER_CABLU_TITLU) if cablu else None
	fapta = None
	if f.get("pereche"):
		text = text + u"\n" + _t(T_PERECHE_SATELIT) % (_curat(f.get("pereche_nume") or u"", 60) or u"?",
			f.get("pereche_lista") or _t(LISTA_PERECHE["userbouquet.hds_t2.tv"]))
		fapta = F_SATELIT
	detaliu = _detaliu(_t(D_FARA_TUNER_TIP) % (NUME_FEL_REF.get(f.get("fel"), u"?"), f.get("tunere") or u"?"))
	v = _verdict(FARA_TUNER_TIP, d, text=text, titlu=titlu, fapta=fapta, detaliu=detaliu)
	if fapta:
		v["pereche"] = f["pereche"]
	return v


def _pasiPornite():
	"""decryption steps setting on (Components/HdsPasiDecriptare.pornit); without module, False"""
	try:
		from Components import HdsPasiDecriptare as P
		return P.pornit()
	except Exception:
		return False


def _pasi_noteaza(r, C, d, t0, acum):
	"""Decryption step lines for the played DVB channel (HdsPasiDecriptare.noteaza_din), or
	None when disabled (nothing is read)."""
	try:
		from Components import HdsPasiDecriptare as P
		if not P.pornit():
			return None
		return P.noteaza_din(r, C, d, t0, acum)
	except Exception as e:
		print("[HdsEcranNegru] pasii decriptarii: %s: %s" % (type(e).__name__, e))
		return None


def _pasi_uita():
	"""No DVB channel on the TV (radio, file, stream, nothing): old steps are orphaned."""
	try:
		from Components import HdsPasiDecriptare as P
		if P.jurnal_tv() is not None:
			P.uita()
	except Exception:
		pass


def _stare_acces(ref):
	"""Use only the current service's recent status. The legacy result outlives it."""
	try:
		from Components import HdsDiagnosticAcces
		c = HdsDiagnosticAcces.stare(ref.toString()).get("corelare_video") or {}
		if c.get("ecm") == "found" and 0 <= c.get("ecm_varsta_ms", -1) <= HdsDiagnosticAcces.CORELARE_S * 1000:
			return "found"
		return c.get("verdict")
	except (ImportError, AttributeError, KeyError, TypeError, ValueError):
		return None


def _icam_fara_modul(ref, caids):
	"""Unlocalized text of the ICAM channel with SoftCSA denied (Components/HdsSoftCsa.canalIcamFaraSoftCsa), otherwise
	""; reference is from navigation (channel, not relay). "" on error."""
	try:
		from Components import HdsSoftCsa
		return HdsSoftCsa.TEXT_ICAM_CANAL if HdsSoftCsa.canalIcamFaraSoftCsa(ref.toString(), caids) else ""
	except Exception:
		return ""


def _cam_start():
	"""Service startup, also for CAM response (HdsCommon.ecm_active): the previously written response belongs to the previous
	channel. CAM converters find this themselves from evStart, but only when awake."""
	try:
		from Components.Converter import HdsCommon as C
		C.cam_start()
	except Exception:
		pass


def _in_standby():
	try:
		from Screens.Standby import inStandby
		return inStandby is not None
	except Exception:
		return False


def _radio_vizibil():
	"""Radio screen is visible on a radio station (not as a background for a TV channel with audio only)."""
	try:
		from Components.HdsRadioSetari import ecran_radio_vizibil, ecran_numai_sunet
		return bool(ecran_radio_vizibil()) and not ecran_numai_sunet()
	except Exception:
		return False


def _piste_video(info):
	"""Number of video tracks in the stream played via GStreamer (lib/service/servicemp3.cpp, getInfo(sUser+17)); -1
	if unknown (before preroll, different playback service, older kernel)."""
	try:
		from enigma import iServiceInformation
		v = info.getInfo(iServiceInformation.sUser + 17) if info is not None else -1
		return int(v) if v is not None else -1
	except Exception:
		return -1


def player_fara_marime(tip, serviceapp=None):
	"""True for ServiceApp players without a reliable video size: 5001, 5002, or 4097 replaced by one of them (`serviceapp`
	= (replace, player), from config.plugins.serviceapp.servicemp3 when missing). For a live
	stream, gstplayer does not send image size (no "v_c", thus no evVideoSizeChanged and sVideoHeight 0), and ServiceApp
	does not provide the number of video tracks (sUser+17 = -1), even though the decoder shows the image (measured on receiver,
	0.8.0, OZG1: /proc/stb/vmpeg/0 720x576, while ServiceApp 0x0). In that case, "audio only" cannot be determined."""
	try:
		tip = int(tip)
	except (TypeError, ValueError):
		return False
	if tip in (5001, 5002):
		return True
	if tip != 4097:
		return False
	if serviceapp is None:
		try:
			from Components.config import config
			s = config.plugins.serviceapp.servicemp3
			serviceapp = (bool(s.replace.value), s.player.value)
		except Exception:
			return False
	return bool(serviceapp[0]) and serviceapp[1] in ("gstplayer", "exteplayer3")


def _piste_audio(service):
	try:
		a = service.audioTracks() if service is not None else None
		return int(a.getNumberOfTracks()) if a is not None else 0
	except Exception:
		return 0


def _inregistrari(nav):
	"""Names of current recordings (max ten: first ones named, others counted)."""
	nume = []
	try:
		for t in nav.RecordTimer.timer_list:
			if getattr(t, "justplay", False) or not t.isRunning():
				continue
			nume.append(_curat(getattr(t, "name", u""), 60))
			if len(nume) >= 10:
				break
	except Exception:
		pass
	return [n for n in nume if n]


def ref_selectata(infobar):
	"""Last selected channel in the list (started or refused), as eServiceReference, or None."""
	lista = getattr(infobar, "servicelist", None)
	try:
		ref = lista.getCurrentSelection() if lista is not None else None
		if ref is not None and ref.valid():
			return ref
	except Exception:
		pass
	try:
		from Components.config import config
		from enigma import eServiceReference
		text = config.tv.lastservice.value
		return eServiceReference(text) if text else None
	except Exception:
		return None


def _blocat_parinti(infobar):
	"""(selected channel is parental locked, its name) when nothing works."""
	try:
		from Components.config import config
		if not (config.ParentalControl.configured.value and config.ParentalControl.servicepinactive.value):
			return False, u""
		from Components.ParentalControl import parentalControl
		ref = ref_selectata(infobar)
		if ref is None:
			return False, u""
		if parentalControl.getProtectionLevel(ref.toCompareString()) == -1:
			return False, u""
		nume = u""
		try:
			from ServiceReference import ServiceReference
			nume = ServiceReference(ref).getServiceName()
		except Exception:
			nume = u""
		return True, _curat(nume)
	except Exception:
		return False, u""
