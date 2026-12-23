# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsEgalizator.py: equalizer settings in the processor and their link to the kernel engine (eHdsEgalizator,
# lib/service/hdsegalizator.cpp). Screen: Menu > Audio > Equalizer (Screens/HdsEgalizator.py); web: /equalizer
# (Plugins/Extensions/HdsWebControl/egalizator_web.py). Both use only the functions here.
#
# Settings (config.hds_egalizator): enabled (global), preset, the 10 bands (text "b0,b1,...,b9" in dB, -24..+18),
# Night mode, level (matching loudness against board sound, -12..+12 dB), volume (automatic / in equalizer / on board),
# and ALSA board (default "default"). Presets set the bands and Night mode; a band changed manually makes the
# preset manual. The Manual preset is kept separately (bands, level, compression, and effect), so it can be recalled
# after trying another preset. Old settings without this memory start from the active values, without losses.
#
# Special effects (default none) use the same engine; a standard preset turns them off, Manual recalls them.
# Per channel: a channel can have its own settings (preset, bands, Night, level, effect), kept in FISIER_POSTURI (JSON, at most
# MAX_POSTURI channels, written only after a change, with PAUZA_SCRIERE_S between change and writing, so repeated presses
# do not write to eMMC every time). At the start of each service (evStart, before the PMT chooses the track),
# the engine receives the channel settings or the global ones.
#
# What the screen says (textStare): from the engine state and the reason for the current channel (channel: yes,
# stopped, pause, tv, recording, format, no-aac-decoder...), with the transition to the sound bar (HdsSunet.state)
# for AC3/DTS. Track type is read from /proc at most once every FEL_MAX_S or upon service change (felPistei), not
# at every screen refresh. Technical data (randuriTehnice) are in groups, in words; GStreamer element names and raw
# text remain only in "Raw text" on the web.
#
# "For this channel" set to No: the channel forgets its settings and uses the regular settings, which the screen and
# web show from that moment (comutaPePost); regular settings change only if the user changes them afterwards.
#
# TV channels: the equalizer also works for TV channels (MPEG, AAC, AC-3 / E-AC-3 when the image has the decoder), kept according to the image
# clock in the engine (hdsegalizator.h). TV settings (Yes by default) and potrivire_tv (sound later or earlier than the
# image, -300..300 ms) are on the web, under "For tests and adjustments", like volume and ALSA board.
#
# Via board (only HiSilicon, the "board equalizer" section below): with tv_placa (Not from factory) on TV channels the bands
# (gathered in 5) apply the sound board equalizer, without delay; the engine no longer takes TV sound (setTv 0), and
# effects and compression are not heard on TV. The board equalizer stops at radio, IPTV, movies, when
# equalizer is stopped, in standby and at interface startup (bringing to zero, so nothing remains on after a crash).
# After a fallback to board with tv-no-clock on HiSilicon, if picture works but board sound doesn't (board remained
# without track), the service starts again once (restarts board sound). Board fallback
# (FAA1612R): on HiSilicon the processor path often cannot catch the picture at TV (the audio PES reaches the CPU too
# late, measured by EGZ7); after the first TV failure the engine leaves TV to the board until the interface restarts
# (tv_oprit_pornire). From then on the board equalizer applies the bands to TV channels, so the equalizer is still
# heard instead of the plain board sound. Nothing changes while the processor path works.
#
# Without engine (kernel without eHdsEgalizator, PC) everything continues without effect: settings are kept, and the text says
# the equalizer is missing from the receiver software. The top part does not import enigma: it is tested on PC.

from __future__ import absolute_import

import io
import json
import os
import re
import threading
import time

BENZI = 10
FRECVENTE = (31.25, 62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
ETICHETE = ("31 Hz", "63 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz")
DB_MIN = -24
DB_MAX = 18
NIVEL_MIN = -12
NIVEL_MAX = 12
FISIER_POSTURI = "/etc/enigma2/hds-egalizator-posturi.json"
MAX_POSTURI = 300
PAUZA_SCRIERE_S = 3.0
MANUAL = "manual"
FEL_MAX_S = 10.0
VOLUM_ALEGERI = ("auto", "aici", "placa")
POTRIVIRE_TV_MIN = -300
POTRIVIRE_TV_MAX = 300
POTRIVIRE_TV_PAS = 10
VOLUM_MOTOR = {"auto": 0, "aici": 1, "placa": 2}


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: table texts are translated upon use."""
	return text


def _t(text):
	"""Translation enigma2 (_ function from builtins), or the text itself on PC."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


# key, name, the 10 bands (dB), Night mode. Values are starting points, to be adjusted by ear.
PRESETARI = (
	("normal", N_("Normal"), (0, 0, 0, 0, 0, 0, 0, 0, 0, 0), False),
	("voce", N_("Voce și știri"), (-6, -4, -2, 0, 2, 4, 4, 3, 0, -2), False),
	("pop", N_("Pop"), (2, 3, 2, 0, -1, -1, 0, 2, 3, 3), False),
	("rock", N_("Rock"), (5, 4, 2, -1, -2, -1, 1, 3, 4, 4), False),
	("clasica", N_("Clasică"), (0, 0, 0, 0, 0, 0, 0, 1, 2, 3), False),
	("bas", N_("Bas mai mult"), (7, 6, 4, 1, 0, 0, 0, 0, 0, 0), False),
	("noapte", N_("Mod de noapte"), (-4, -3, -1, 0, 1, 2, 2, 1, 0, -1), True),
)
NUME_MANUAL = N_("Manual")
CHEI_PRESETARI = tuple(p[0] for p in PRESETARI)

# Order is the same as the numeric identifiers in hdsegalizator_dsp.h.
EFECTE = (
	("fara", N_("Fără efecte")), ("ecou", N_("Ecou")), ("ping-pong", N_("Ecou dublu (ping-pong)")),
	("camera", N_("Reverb cameră")), ("sala", N_("Reverb sală")), ("catedrala", N_("Reverb catedrală")),
	("stadion", N_("Stadion")), ("chorus", N_("Cor (chorus)")), ("flanger", N_("Flanger")),
	("phaser", N_("Phaser")), ("tremolo", N_("Tremolo")), ("vibrato", N_("Vibrato")),
	("stereo", N_("Stereo lărgit")), ("radio", N_("Radio vechi")), ("telefon", N_("Telefon")),
	("karaoke", N_("Fără voce (karaoke)")),
)
CHEI_EFECTE = tuple(e[0] for e in EFECTE)


def curataEfect(cheie):
	return cheie if isinstance(cheie, str) and cheie in CHEI_EFECTE else "fara"


def numeEfecte():
	return [(cheie, _t(nume)) for cheie, nume in EFECTE]


def numeEfect(cheie):
	return _t(EFECTE[CHEI_EFECTE.index(curataEfect(cheie))][1])

# what is happening with the current channel (reason given by the engine) -> text on screen
TEXTE_POST = {
	"oprit": N_("Egalizatorul e oprit. Sunetul merge ca de obicei, prin placa de sunet."),
	"pauza": N_("Pauză. Sunetul revine cu egalizator când pornești din nou."),
	"tv": N_("La canalele TV egalizatorul e oprit din setări. Sunetul merge prin placa de sunet."),
	"tv-oprit-pornire": N_("Proba egalizatorului la TV a eșuat pe acest model. Sunetul merge prin placa de sunet. Nu mai încearcă până la repornirea interfeței."),
	"inregistrare": N_("La înregistrări și la pauza cu reluare (timeshift) egalizatorul nu lucrează. Sunetul merge prin placa de sunet."),
	# TV with audio other than MPEG, radio with audio without decoder on this receiver (e.g., AC-3 on an image without it), DTS
	"format": N_("Postul acesta are sunet %s, pe care egalizatorul nu îl poate lua aici. Sunetul merge prin placa de sunet."),
	"trecere": N_("Sunetul pleacă neschimbat spre bara de sunet: egalizatorul, volumul și modul de noapte le reglezi din bara de sunet."),
	"fara-decodor-mpeg": N_("Egalizatorul nu poate porni: receptorul nu are decodorul MPEG audio."),
	"fara-gstreamer": N_("Egalizatorul nu poate porni: lipsește decodarea sunetului în procesor (GStreamer)."),
	"fara-alsa": N_("Egalizatorul nu poate porni: placa de sunet nu se poate folosi din procesor."),
	# cards without HiSilicon card clock (Broadcom, Vu+): processor path is not heard there, so radio and streams remain
	# on the card (hdsegalizator.cpp, procesorNeprobat); same text as no-alsa, already translated
	"placa-neprobata": N_("Egalizatorul nu poate porni: placa de sunet nu se poate folosi din procesor."),
	"fara-sunet": N_("Postul acesta nu are sunet."),
	"nimic": N_("Nu merge niciun post acum. Setările se aplică la următorul post de radio."),
	"fara-motor": N_("Egalizatorul lipsește din programul acestui receptor. Setările se păstrează, dar nu se aud."),
}
TEXTE_MOTIV = {
	"fara-date-la-pornire": N_("nu au venit date de sunet de la post"),
	"demux-refuzat": N_("fluxul postului nu s-a putut citi"),
	"alsa-refuzat": N_("placa de sunet nu a primit sunetul"),
	"alsa-cazut": N_("placa de sunet s-a oprit"),
	"placa-oprita": N_("ieșirea plăcii de sunet pentru procesor e oprită"),
	"eroare-decodare": N_("sunetul nu s-a putut decoda"),
	"eroare-gstreamer": N_("decodorul nu a pornit"),
	"fara-decodor-aac": N_("receptorul nu are decodor AAC"),
	"fara-decodor-mpeg": N_("receptorul nu are decodorul MPEG audio"),
	"fara-decodor-dolby": N_("receptorul nu are decodor pentru acest sunet Dolby"),
	"fara-gstreamer": N_("lipsește decodarea sunetului în procesor"),
	"fara-alsa": N_("placa de sunet nu se poate folosi din procesor"),
	"latm-nesuportat": N_("felul acesta de AAC nu se poate decoda încă"),
	"format-necunoscut": N_("felul sunetului nu s-a recunoscut"),
	"fisier-lipsa": N_("fișierul probei nu există"),
	"wav-refuzat": N_("fișierul probei nu s-a putut scrie"),
	"tv-fara-ceas": N_("receptorul nu a dat ceasul imaginii"),
	"tv-nepotrivit": N_("sunetul nu s-a putut potrivi cu imaginea"),
	"meson-daemon": N_("ieșirea de sunet este folosită de serviciul audio al receptorului"),
}
MOTIV_NECUNOSCUT = N_("o eroare neașteptată")
TEXT_ESUAT = N_("Egalizatorul nu a putut porni la acest post (%s). Sunetul merge prin placa de sunet.")
TEXT_MERGE = N_("Se aude cu egalizator: %s.")
TEXT_PROBA = N_("Probă din fișier, cu egalizator: %s.")
TEXT_PROBA_OPRIT = N_("Probă din fișier, cu egalizator: %s. Proba merge și cu egalizatorul oprit.")
TEXT_DEBIT_CAM = N_("cam %d kbit/s")
TEXT_PORNESTE = N_("Pornește egalizatorul la acest post...")
# TV channel: card plays audio from the first frame until the equalizer takes over (state: taken 0; lib/service/hdsegalizator.h)
TEXT_TV_PE_PLACA = N_("Canal TV: sunetul pornește pe placa de sunet, fără întârziere, și trece în egalizator după o clipă.")
TEXT_FARA_DATE = N_("Postul nu mai trimite sunet. Egalizatorul așteaptă.")
TEXT_PRIN_PLACA = N_("La canalele TV egalizatorul îl aplică placa de sunet, la fiecare canal și fără întârziere, în 5 benzi. Efectele speciale și comprimarea se aud numai la radio.")
# board fallback after a TV failure of the processor path (FAA1612R)
TEXT_PLACA_REZERVA = N_("La canalele TV egalizatorul îl aplică acum placa de sunet, în 5 benzi, fiindcă prin procesor sunetul TV nu a mers. Efectele se aud numai la radio.")
# scrambled channel that is not descrambled now: no audio reaches the equalizer (FAA1612R)
TEXT_CODAT = N_("Canalul este codat și acum nu e decodat, deci nu vine sunet de la el, nici la egalizator.")

_STARE = {"memorie": None, "nav": None, "ceas": None, "incercari": 0, "pornit": False, "ascultatori": [],
	"post": None, "legat_motor": False, "placa": None, "placa_exista": None, "proba": None, "repornit_ref": None,
	"verifica_muta": None, "standby": False, "tv_oprit": False}
_FEL = {"ref": None, "t": 0.0, "val": (None, None)}


def _jurnal(text):
	print("[HdsEgalizator] %s" % text)


# ---------------------------------------------------------------- bands as text

def limiteaza(v, jos, sus):
	try:
		v = int(round(float(v)))
	except (TypeError, ValueError, OverflowError):   # and "1e999" / "Infinity" handwritten
		return 0
	return jos if v < jos else (sus if v > sus else v)


def benziDinText(text):
	"""Text "0,2,-3,..." -> list of 10 integers in -24..+18; missing values and garbage become 0."""
	parti = (text or "").replace(";", ",").split(",")
	rez = []
	for i in range(BENZI):
		rez.append(limiteaza(parti[i], DB_MIN, DB_MAX) if i < len(parti) and parti[i].strip() else 0)
	return rez


def textDinBenzi(benzi):
	return ",".join(str(limiteaza(b, DB_MIN, DB_MAX)) for b in list(benzi)[:BENZI])


def presetare(cheie):
	for p in PRESETARI:
		if p[0] == cheie:
			return p
	return None


def presetareDupaBenzi(benzi, noapte):
	"""Preset that has exactly these bands and this Night mode, or MANUAL."""
	b = [limiteaza(x, DB_MIN, DB_MAX) for x in benzi]
	for p in PRESETARI:
		if list(p[2]) == b and bool(p[3]) == bool(noapte):
			return p[0]
	return MANUAL


def numePresetare(cheie):
	p = presetare(cheie)
	return _t(p[1]) if p else _t(NUME_MANUAL)


def alegeriPresetare():
	return [(p[0], _t(p[1])) for p in PRESETARI] + [(MANUAL, _t(NUME_MANUAL))]


def textDb(v):
	"""+3 dB / 0 dB / −3 dB (typographic minus, readable from 3 m)."""
	v = int(v)
	if v > 0:
		return u"+%d dB" % v
	if v < 0:
		return u"−%d dB" % (-v)
	return u"0 dB"


# ---------------------------------------------------------------- settings

def initConfig():
	from Components.config import config
	if "hds_egalizator" in config.content.items:
		return
	from Components.config import ConfigSubsection, ConfigYesNo, ConfigSelection, ConfigText
	config.hds_egalizator = ConfigSubsection()
	c = config.hds_egalizator
	c.pornit = ConfigYesNo(default=False)
	c.presetare = ConfigSelection(default="normal", choices=alegeriPresetare())
	c.benzi = ConfigText(default=textDinBenzi([0] * BENZI), fixed_size=False)
	c.noapte = ConfigYesNo(default=False)
	c.efect = ConfigSelection(default="fara", choices=numeEfecte())
	# User preset memory is separate from active settings; empty JSON = old settings.
	c.manual = ConfigText(default="", fixed_size=False)
	# level as text ("-3"): ConfigSelection with its choices, read and written only via limiteaza()/str()
	c.nivel = ConfigSelection(default="0", choices=[(str(v), textDb(v)) for v in range(NIVEL_MIN, NIVEL_MAX + 1)])
	c.volum = ConfigSelection(default="auto", choices=[
		("auto", _t("Automat")), ("aici", _t("În egalizator")), ("placa", _t("Pe placa de sunet"))])
	c.placa = ConfigText(default="default", fixed_size=False)
	# TV channels: equalizer for them too (audio synced to image), with matching relative to image
	c.tv = ConfigYesNo(default=True)
	c.potrivire_tv = ConfigSelection(default="0", choices=alegeriPotrivireTv())
	# HiSilicon: for TV channels, card equalizer (5 bands, no delay) instead of the path through the processor
	c.tv_placa = ConfigYesNo(default=False)


def textMsSemn(v):
	"""+40 ms / 0 ms / −40 ms (minus tipografic)."""
	v = int(v)
	if v > 0:
		return u"+%d ms" % v
	if v < 0:
		return u"−%d ms" % (-v)
	return u"0 ms"


def alegeriPotrivireTv():
	return [(str(v), textMsSemn(v)) for v in range(POTRIVIRE_TV_MIN, POTRIVIRE_TV_MAX + 1, POTRIVIRE_TV_PAS)]


def setariGlobale():
	from Components.config import config
	c = config.hds_egalizator
	benzi = benziDinText(c.benzi.value)
	return {"presetare": c.presetare.value, "benzi": benzi, "noapte": bool(c.noapte.value),
		"nivel": limiteaza(c.nivel.value, NIVEL_MIN, NIVEL_MAX), "efect": curataEfect(c.efect.value)}


def _curataSetari(d):
	"""A settings dictionary from file or web -> only known keys, with valid values."""
	if not isinstance(d, dict):
		return None
	benzi = d.get("benzi")
	if isinstance(benzi, (list, tuple)):
		benzi = [limiteaza(x, DB_MIN, DB_MAX) for x in list(benzi)[:BENZI]] + [0] * max(0, BENZI - len(benzi))
	else:
		benzi = benziDinText(benzi if isinstance(benzi, str) else "")
	noapte = bool(d.get("noapte"))
	cheie = d.get("presetare")
	if cheie not in CHEI_PRESETARI and cheie != MANUAL:
		cheie = presetareDupaBenzi(benzi, noapte)
	rez = {"presetare": cheie, "benzi": benzi, "noapte": noapte,
		"nivel": limiteaza(d.get("nivel", 0), NIVEL_MIN, NIVEL_MAX), "efect": curataEfect(d.get("efect"))}
	if rez["efect"] != "fara":
		rez["presetare"] = MANUAL
	if isinstance(d.get("manual"), dict):
		m = d["manual"]
		rez["manual"] = _curataSetari({k: m[k] for k in ("benzi", "noapte", "nivel", "efect") if k in m})
	return rez


def reglajManual(pePost=False, cheie=None):
	"""User preset for the chosen domain; for old settings, all active values are kept."""
	from Components.config import config
	if pePost:
		s = memorie().ia(cheie if cheie is not None else postAcum()[0])
		if s:
			return _curataSetari(s.get("manual") or s)
	try:
		m = json.loads(config.hds_egalizator.manual.value)
	except (TypeError, ValueError):
		m = None
	return _curataSetari(m) if isinstance(m, dict) else setariGlobale()


# ---------------------------------------------------------------- stations with their settings

def cheiePost(ref):
	"""Channel key: first 10 fields of the reference (without name and path), lowercase; None for files and streams
	(per-channel settings are only for channels). A streaming radio station with its own numbers (locations added by extensions) is a
	channel; a manually created row with zero numbers is not: all would have the same key."""
	if ref is None:
		return None
	text = ref if isinstance(ref, str) else ref.toString()
	parti = text.split(":")
	if len(parti) < 10 or not parti[0].isdigit():
		return None
	if len(parti) > 10 and parti[10].strip():
		if parti[2].lower() != "2" or not any(p.strip("0") for p in parti[3:7]):
			return None         # playback from file or stream
	return ":".join(p.lower() for p in parti[:10]) + ":"


class MemoriePosturi(object):
	"""Settings remembered per channel, in FISIER_POSTURI; writing is delayed by PAUZA_SCRIERE_S (external clock)."""

	def __init__(self, cale=FISIER_POSTURI, ceas=time.time):
		self.cale = cale
		self.ceas = ceas
		self.date = None
		self.de_scris_la = None

	def _incarca(self):
		if self.date is not None:
			return
		self.date = {}
		try:
			with io.open(self.cale, "r", encoding="utf-8") as f:
				brut = json.load(f)
		except (IOError, OSError, ValueError):
			return
		posturi = brut.get("posturi") if isinstance(brut, dict) else None
		if not isinstance(posturi, dict):
			return
		for cheie, v in list(posturi.items())[:MAX_POSTURI]:
			s = _curataSetari(v)
			if s is not None and cheiePost(cheie) == cheie:
				s["pus"] = v.get("pus", 0) if isinstance(v.get("pus", 0), (int, float)) else 0
				self.date[cheie] = s

	def ia(self, cheie):
		self._incarca()
		d = self.date.get(cheie) if cheie else None
		return dict(d) if d else None

	def pune(self, cheie, setari):
		if not cheie:
			return False
		self._incarca()
		s = _curataSetari(setari)
		if s is None:
			return False
		s["pus"] = int(self.ceas())
		self.date[cheie] = s
		if len(self.date) > MAX_POSTURI:
			for vechi in sorted(self.date, key=lambda k: self.date[k].get("pus", 0))[:len(self.date) - MAX_POSTURI]:
				del self.date[vechi]
		self.de_scris_la = self.ceas() + PAUZA_SCRIERE_S
		return True

	def sterge(self, cheie):
		self._incarca()
		if cheie in self.date:
			del self.date[cheie]
			self.de_scris_la = self.ceas() + PAUZA_SCRIERE_S
			return True
		return False

	def numar(self):
		self._incarca()
		return len(self.date)

	def scrieDaca(self, fortat=False):
		"""Writes the file if the pause has passed since the last change (or now, if forced). -> True if written."""
		if self.de_scris_la is None or (not fortat and self.ceas() < self.de_scris_la):
			return False
		self.de_scris_la = None
		text = json.dumps({"versiune": 1, "posturi": self.date}, ensure_ascii=False, sort_keys=True, indent=0)
		nou = self.cale + ".nou"
		try:
			with io.open(nou, "w", encoding="utf-8") as f:
				f.write(text)
			os.replace(nou, self.cale)
			return True
		except (IOError, OSError) as e:
			_jurnal("fisierul posturilor nu s-a scris: %s" % e)
			return False


def memorie():
	if _STARE["memorie"] is None:
		_STARE["memorie"] = MemoriePosturi()
	return _STARE["memorie"]


# ---------------------------------------------------------------- engine

def motor():
	"""eHdsEgalizator from kernel, or None (image without it, PC)."""
	try:
		from enigma import eHdsEgalizator
	except ImportError:
		return None
	try:
		return eHdsEgalizator.getInstance()
	except Exception as e:
		_jurnal("motorul nu raspunde: %s" % e)
		return None


def _refAcum():
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
		return nav.getCurrentlyPlayingServiceReference() if nav else None
	except Exception:
		return None


def postAcum():
	"""(key, name, reference as text) of the running channel, or (None, "", "")."""
	ref = _refAcum()
	if ref is None:
		return None, u"", u""
	nume = u""
	try:
		from ServiceReference import ServiceReference
		nume = ServiceReference(ref).getServiceName() or u""
	except Exception:
		pass
	try:
		text = ref.toString()
	except Exception:
		text = u""
	return cheiePost(text), nume, text


def comutaPePost(v, pePost):
	"""What the screen and web show after "For this channel" is toggled: on No, common settings (channel will forget
	its own on Keep, and changes from now on change common settings); on Yes, current settings remain and become the
	channel's. `v` = {preset, bands, night, level, ...}; -> new dictionary, with "pe_post"."""
	rez = dict(v, benzi=list(v.get("benzi") or [0] * BENZI))
	if not pePost:
		g = setariGlobale()
		rez.update(presetare=g["presetare"], benzi=list(g["benzi"]), noapte=g["noapte"], nivel=g["nivel"], efect=g["efect"])
	rez["pe_post"] = bool(pePost)
	return rez


def setariEfective(cheie=None):
	"""`cheie` channel settings if they exist, otherwise global ones; with "pe_post" True/False."""
	d = memorie().ia(cheie) if cheie else None
	if d:
		d["pe_post"] = True
		return d
	g = setariGlobale()
	g["pe_post"] = False
	return g


# Headset / Bluetooth speaker (Components/HdsBluetoothSunet.py writes the bluealsa ALSA device here while the headset
# is connected): TV channel and satellite radio audio is taken by the engine (read from demuxer, decoded in processor, synced
# to image clock with delay reported by ALSA) and sent to the headset, not the card. On cards that do not provide a copy
# of their audio (HiSilicon) there is no other path. Equalizer remains the user's choice: off = flat bands, no effects.
FISIER_BLUETOOTH = "/var/run/hds-bt-sunet"


CEAS_PLACA = "/proc/msp/sync00"            # HiSilicon cards with card clock: engine's TV path is measured there
NOD_BTAUDIO = "/proc/stb/audio/btaudio"    # cards that send audio to the headset themselves (Vu+ 4K, Dream ONE/TWO)


def cascaPrinMotor():
	"""True where channel audio reaches the headset only through the engine: without the card's btaudio node and with HiSilicon
	card clock (on others, e.g., H8 or Broadcom, the engine does not sync to the image on TV)."""
	return os.path.exists(CEAS_PLACA) and not os.path.exists(NOD_BTAUDIO)


def dispozitivBluetooth():
	"""ALSA device of the connected headset (bluealsa:DEV=...,PROFILE=a2dp) or None; None also on cards where the headset does not pass
	through the engine (cascaPrinMotor)."""
	if not cascaPrinMotor():
		return None
	try:
		with open(FISIER_BLUETOOTH) as f:
			d = f.read(256).strip()
	except (IOError, OSError):
		return None
	return d or None


def _pornitMotor(pornit):
	"""Engine runs when the equalizer is turned on by the user or when audio goes to a Bluetooth headset."""
	return 1 if (pornit or dispozitivBluetooth()) else 0


def _intarziereBluetooth():
	try:
		from Components.config import config
		return int(config.hds_bt_sunet.intarziere.value)
	except Exception:
		return 0


def trimiteLaMotor(setari, m=None):
	"""Bands, Night, level, effect, volume and card -> engine (without turned on)."""
	m = m if m is not None else motor()
	if m is None:
		return False
	from Components.config import config
	c = config.hds_egalizator
	bt = dispozitivBluetooth()
	if bt and not c.pornit.value and _STARE.get("proba") is None:
		# headset only: audio passes unchanged (flat bands, no Night, no effects)
		setari = dict(setari, benzi=[0.0] * len(setari["benzi"]), noapte=False, nivel=0.0, efect="fara")
	for i, v in enumerate(setari["benzi"]):
		m.setBanda(i, float(v))
	m.setNoapte(1 if setari["noapte"] else 0)
	m.setNivel(float(setari["nivel"]))
	if hasattr(m, "setEfect"):
		m.setEfect(CHEI_EFECTE.index(curataEfect(setari.get("efect"))))
	# in headset, volume is applied by the engine (card no longer touches the audio going to bluealsa)
	m.setVolumAici(1 if bt else VOLUM_MOTOR.get(c.volum.value, 0))
	m.setPlacaAlsa(bt or c.placa.value or "default")
	# an older engine (without TV channels) does not have these two functions
	if hasattr(m, "setPotrivireTv"):
		m.setPotrivireTv(limiteaza(limiteaza(c.potrivire_tv.value, POTRIVIRE_TV_MIN, POTRIVIRE_TV_MAX) +
			(_intarziereBluetooth() if bt else 0), POTRIVIRE_TV_MIN, POTRIVIRE_TV_MAX))
	if hasattr(m, "setDolbyDecodat"):
		# in headset, Dolby audio is decoded anyway (headset does not receive the stream unchanged)
		m.setDolbyDecodat(1 if (bt or dolbyDecodat()) else 0)
	if hasattr(m, "setTv"):
		# settings["tv"]: test from screen (try), otherwise saved setting
		tv = setari.get("tv")
		tv = c.tv.value if tv is None else tv
		if _prinPlaca(setari):
			tv = False
		if bt:
			tv = True       # headset: and TV channels
		m.setTv(1 if tv else 0)
	return True


def dolbyDecodat():
	"""True when the equalizer can decode AC-3 / E-AC-3 audio of a channel in the processor: AC3 switch
	(/proc/stb/audio/ac3, HdsSunet.efectiv; E-AC-3 follows it) is on downmix. On passthrough to amplifier, audio leaves
	unchanged, as before. When the driver has the switch but the value is unknown, it stays on the card."""
	try:
		from Components import HdsSunet
		v = HdsSunet.efectiv("ac3")
	except Exception:
		return False
	if v == HdsSunet.TRECERE:
		return False
	if v == HdsSunet.DOWNMIX:
		return True
	try:
		from Components.AVSwitch import AUDIO_CHOICES
		if not AUDIO_CHOICES.get("ac3"):
			return True             # no switch
	except Exception:
		return False
	# on HiSilicon the switch is not read: not yet written by image = user setting (Factory default Yes = downmix)
	try:
		from Components.config import config
		return bool(config.av.downmix_ac3.value)
	except Exception:
		return False


def laBluetooth():
	"""Headset connected or disconnected (Components/HdsBluetoothSunet.py, from any thread): settings are reapplied to the
	enigma2 thread, and the service chooses the track again (audio goes to headset or back to card)."""
	try:
		from twisted.internet import reactor
		reactor.callFromThread(_aplicaBluetooth)
	except Exception:
		_aplicaBluetooth()


def laIntarziereBluetooth():
	"""Different headset delay (from Bluetooth screen or page): only TV matching is reapplied, without stopping."""
	try:
		from twisted.internet import reactor
		reactor.callFromThread(aplica)
	except Exception:
		aplica()


def _aplicaBluetooth():
	try:
		# other ALSA output: current session closes (setPornit 0 chooses track again, on card), then app starts a new
		# one to the current output (headset or card); setPlacaAlsa alone is seen only at the next session
		m = motor()
		if m is not None:
			m.setPornit(0)
		aplica()
	except Exception as e:
		_jurnal("casca Bluetooth: %s" % e)


def laComutatorAc3():
	"""From Components/AVSwitch.writeAudioChoice, after a write to the AC3 switch: engine learns if it can still
	take Dolby audio (only if engine already exists; at startup, app sets it)."""
	try:
		from enigma import eHdsEgalizator
		m = eHdsEgalizator.existent()
	except Exception:
		return
	if m is not None and hasattr(m, "setDolbyDecodat"):
		try:
			m.setDolbyDecodat(1 if (dispozitivBluetooth() or dolbyDecodat()) else 0)
		except Exception as e:
			_jurnal("comutatorul AC3: %s" % e)


# ---------------------------------------------------------------- board equalizer: commands and thread
#
# Why: on TV channels on HiSilicon, sound reaches the processor only with -60..+40 ms before the shown image (board starts
# its sound with ~50 ms in buffer), and the path through decoding, ALSA, and board requires over 100 ms; thus the
# processor equalizer catches only part of channel changes (measured on SF8008, work EGZ7). However, the board has a
# parametric equalizer on each output (PEQ, 5 bands), applied directly to its sound: without delay and without sync.
#
# How: the user's 10 bands are added in 5 (adjacent band pairs: low shelf, three bells, high shelf, +/-15 dB; the whole
# curve drops with the highest boost, so the sound does not clip), then written to outputs HDMI0, DAC0, and SPDIF0
# through the commands of text /proc/msp/sound0 ("HDMI0 peq band0 freq 125", "... gain -3.500", "HDMI0 peq on") and read
# back from the same file. Writes are done by a separate thread (Worker); the interface thread only requests the
# desired state (cere()), the last request wins. "Off" sets the factory bands and turns off PEQ, so nothing remains set.

PEQ_PROC = "/proc/msp/sound0"
PEQ_SYNC = "/proc/msp/sync00"
PEQ_PORTURI = ("HDMI0", "DAC0", "SPDIF0")
PEQ_BENZI = 5
PEQ_CASTIG_MAX = 15.0
# driver's factory bands (read on SF8008): bells, Q 2.0, 0 dB
PEQ_FABRICA = (("PK", 120, 2.0, 0.0), ("PK", 500, 2.0, 0.0), ("PK", 1500, 2.0, 0.0), ("PK", 5000, 2.0, 0.0),
	("PK", 10000, 2.0, 0.0))
# the 10 equalizer bands (31 Hz .. 16 kHz) in pairs -> (type, frequency, Q) on card
PEQ_PERECHI = (("LS", 63, 0.7), ("PK", 177, 0.7), ("PK", 707, 0.7), ("PK", 2828, 0.7), ("HS", 8000, 0.7))


def peqExista(proc=PEQ_PROC, sync=PEQ_SYNC):
	"""HiSilicon receiver with card equalizer: card sync and audio file."""
	return os.path.exists(sync) and os.path.exists(proc)


def peqBenzi(benzi):
	"""10 bands (dB) -> 5 card bands [(type, frequency, Q, gain dB)]: average of each pair, whole curve lowered
	by the highest boost (no clipping), then in +/-PEQ_CASTIG_MAX."""
	b = [float(x) for x in list(benzi)[:10]] + [0.0] * max(0, 10 - len(benzi))
	medii = [(b[2 * i] + b[2 * i + 1]) / 2.0 for i in range(PEQ_BENZI)]
	sus = max(0.0, max(medii))
	rez = []
	for i, (tip, f, q) in enumerate(PEQ_PERECHI):
		g = max(-PEQ_CASTIG_MAX, min(PEQ_CASTIG_MAX, medii[i] - sus))
		rez.append((tip, f, q, round(g * 2.0) / 2.0))
	return rez


def peqTextCastig(g):
	"""Gain as read by the driver: integer and exactly three decimals (5 -> "5.000", -3.5 -> "-3.500")."""
	m = int(round(abs(g) * 1000.0))
	return u"%s%d.%03d" % (u"-" if g < 0 and m else u"", m // 1000, m % 1000)


def peqComenzi(benzi5):
	"""Commands for a state: benzi5 = list of 5 or None (off: factory bands, then PEQ off). Frequency and
	Q before type, so type limits (low shelf up to 4 kHz, high from 4 kHz) are respected."""
	rez = []
	tinta = benzi5 if benzi5 is not None else PEQ_FABRICA
	for port in PEQ_PORTURI:
		for i, (tip, f, q, g) in enumerate(tinta):
			rez.append(u"%s peq band%d type PK" % (port, i))
			rez.append(u"%s peq band%d freq %d" % (port, i, int(f)))
			rez.append(u"%s peq band%d Q %.1f" % (port, i, float(q)))
			rez.append(u"%s peq band%d type %s" % (port, i, tip))
			rez.append(u"%s peq band%d gain %s" % (port, i, peqTextCastig(g)))
		rez.append(u"%s peq %s" % (port, u"on" if benzi5 is not None else u"off"))
	return rez


_PEQ_BANDA = re.compile(r"Band(\d)\((\w+),(\d+)Hz,(-?\d+)\.(-?\d+)dB,(\d+)\.(\d)Q\)")


def peqCitesteInapoi(text):
	"""Text of /proc/msp/sound0 -> {port: [(type, frequency, Q, gain)] or None (PEQ off on port)}. Driver writes
	negative gain as "-7.-500dB"."""
	rez = {}
	port = None
	for rand in text.splitlines():
		m = re.match(r"^(\w+): Status", rand)
		if m:
			port = m.group(1)
			if port in PEQ_PORTURI:
				rez[port] = None
			continue
		if port in PEQ_PORTURI and ("PEQ Attr" in rand or rez.get(port) is not None):
			for b in _PEQ_BANDA.finditer(rand):
				if rez.get(port) is None:
					rez[port] = []
				intreg, mii = int(b.group(4)), abs(int(b.group(5)))
				neg = b.group(4).startswith("-") or b.group(5).startswith("-")
				g = abs(intreg) + mii / 1000.0
				rez[port].append((b.group(2), int(b.group(3)), int(b.group(6)) + int(b.group(7)) / 10.0, -g if neg else g))
	return rez


def peqPotrivit(citit, benzi5):
	"""Reading back shows exactly the requested state on all ports."""
	for port in PEQ_PORTURI:
		v = citit.get(port, "lipsa")
		if benzi5 is None:
			if v is not None:
				return False
		elif v is None or v == "lipsa" or len(v) != len(benzi5):
			return False
		else:
			for (t1, f1, q1, g1), (t2, f2, q2, g2) in zip(v, benzi5):
				if t1 != t2 or f1 != int(f2) or abs(q1 - q2) > 0.05 or abs(g1 - g2) > 0.01:
					return False
	return True


def peqCitesteFisier(proc=PEQ_PROC):
	try:
		with open(proc) as f:
			return peqCitesteInapoi(f.read())
	except (IOError, OSError):
		return {}


def peqScrie(benzi5, proc=PEQ_PROC):
	"""Writes the state (benzi5 or None) and reads it back. -> (matched, commands refused)."""
	refuzate = 0
	for c in peqComenzi(benzi5):
		try:
			with open(proc, "w") as f:
				f.write(c + "\n")
		except (IOError, OSError):
			refuzate += 1
	try:
		with open(proc) as f:
			text = f.read()
	except (IOError, OSError):
		text = ""
	return peqPotrivit(peqCitesteInapoi(text), benzi5), refuzate


class LucratorPlaca(object):
	"""Thread that writes to the card. cere(benzi5 or None): desired state; last request wins, same state is not written
	again. `jurnal(text)` receives the result of each write."""

	def __init__(self, proc=PEQ_PROC, jurnal=None, scriitor=None):
		self.proc = proc
		self.jurnal = jurnal or (lambda t: None)
		self.scriitor = scriitor or peqScrie
		self.cv = threading.Condition()
		self.dorit = None
		self.are_cerere = False
		self.scris = "nimic"
		self.ok = None  # last write read back identical (None: nothing written yet)
		self.dorit_rezerva = False  # the wanted state comes from the board fallback (FAA1612R)
		self.rezerva_refuzata = False  # a fallback write did not read back: no fallback until the interface restarts
		self.fir = None
		self.cerute = 0
		self.facute = 0

	def cere(self, benzi5, fortat=False, rezerva=False):
		with self.cv:
			stare = None if benzi5 is None else tuple(benzi5)
			if not fortat and stare == self.scris and not self.are_cerere:
				return
			self.dorit = stare
			self.dorit_rezerva = bool(rezerva and stare is not None)
			self.are_cerere = True
			self.cerute += 1
			if self.fir is None:
				self.fir = threading.Thread(target=self._bucla, name="hds-egal-placa")
				self.fir.daemon = True
				self.fir.start()
			self.cv.notify()

	def curataLaPornire(self):
		"""At interface startup: if the card was left with PEQ on (after a crash), it resets it to zero; otherwise it does not write."""
		with self.cv:
			self.dorit = "curata"
			self.are_cerere = True
			self.cerute += 1
			if self.fir is None:
				import _thread
				def incepe():
					threading.current_thread().name = "hds-egal-placa"
					self._bucla()
				self.fir = _thread.start_new_thread(incepe, ())
			self.cv.notify()

	def asteapta(self, timp=5.0):
		"""For testing only: until the last request is written."""
		with self.cv:
			if self.facute < self.cerute:
				self.cv.wait_for(lambda: self.facute >= self.cerute, timp)

	def _bucla(self):
		while True:
			with self.cv:
				while not self.are_cerere:
					self.cv.wait()
				stare = self.dorit
				rezerva = self.dorit_rezerva if stare != "curata" else False
				self.are_cerere = False
				numar = self.cerute
			if stare == "curata":
				stare = None
				citit = peqCitesteFisier(self.proc)
				# only a port with PEQ on is cleared; a port still missing from the file is not set
				if not any(citit.get(p) for p in PEQ_PORTURI):
					with self.cv:
						self.scris = None
						self.ok = True
						self.facute = numar
						self.cv.notify_all()
					continue
			ok, refuzate = self.scriitor(None if stare is None else list(stare), self.proc)
			oprit_rezerva = bool(rezerva and stare is not None and not ok)
			if oprit_rezerva:
				# the fallback was not asked by the user: a board that does not take the bands goes back to factory, once
				self.scriitor(None, self.proc)
			with self.cv:
				self.scris = None if oprit_rezerva else stare
				self.ok = bool(ok)
				if oprit_rezerva:
					self.rezerva_refuzata = True
				self.facute = numar
				self.cv.notify_all()
			if oprit_rezerva:
				self.jurnal("egalizatorul placii nu a primit benzile la TV (citirea inapoi nu se potriveste%s): pus inapoi din "
					"fabrica, fara alta incercare pana la repornirea interfetei" % ("; %d comenzi refuzate" % refuzate if refuzate else ""))
				continue
			if stare is None:
				self.jurnal("egalizatorul placii oprit (benzile din fabrica)%s" % ("" if ok else ", citirea inapoi nu se potriveste"))
			else:
				self.jurnal("egalizatorul placii: %s%s%s" % (", ".join("%s %d Hz %s dB" % (t, f, peqTextCastig(g)) for t, f, q, g in stare),
					"" if ok else "; citirea inapoi nu se potriveste", "; %d comenzi refuzate" % refuzate if refuzate else ""))


def peqPlacaMuta(sync=PEQ_SYNC):
	"""After returning to the card: image runs (VidLocalTime > 0) but card audio does not (AudLocalTime <= 0)."""
	try:
		with open(sync) as f:
			t = f.read()
	except (IOError, OSError):
		return False
	v = re.search(r"VidLocalTime\s*:(-?\d+)", t)
	a = re.search(r"AudLocalTime\s*:(-?\d+)", t)
	return bool(v and a and int(v.group(1)) > 0 and int(a.group(1)) <= 0)


# ---------------------------------------------------------------- board equalizer (HiSilicon, TV channels)

def placaExista():
	"""HiSilicon receiver with card equalizer on outputs (read once)."""
	if _STARE["placa_exista"] is None:
		_STARE["placa_exista"] = peqExista()
	return _STARE["placa_exista"]


def _prinPlaca(setari=None):
	"""The "via tuner" option is selected (or attempted on screen) on a receiver that has it. As on screen and in web, "Via tuner" means On
	TV channels = Yes and tv_placa = Yes: with On TV channels = No, the tuner does not equalize TV, regardless of how tv_placa would have
	remained (the setting changed by other means than the screen or web)."""
	from Components.config import config
	c = config.hds_egalizator
	setari = setari or {}
	v = setari.get("tv_placa")
	tv = setari.get("tv")
	tv = c.tv.value if tv is None else tv
	return bool(placaExista() and tv and (c.tv_placa.value if v is None else v))


def _rezervaPlaca(setari=None):
	"""Board fallback: the engine gave TV back to the board for this interface run (tv_oprit_pornire, after a TV failure
	of the processor path) on a receiver with the board equalizer, with "La canalele TV" = Da. The option "prin placa"
	does not need it (the engine does not take TV there at all)."""
	if not (_STARE["tv_oprit"] and placaExista()):
		return False
	if getattr(_STARE["placa"], "rezerva_refuzata", False):
		return False
	from Components.config import config
	setari = setari or {}
	tv = setari.get("tv")
	return bool(config.hds_egalizator.tv.value if tv is None else tv)


def _tvDirect(ref=None):
	"""Current channel is a TV channel from tuner (not radio, not IPTV, not movie or recording)."""
	ref = _refAcum() if ref is None else ref
	if ref is None:
		return False
	try:
		parti = ref.toString().split(":")
		tip, fel = int(parti[0]), int(parti[2], 16)
		cale = parti[10] if len(parti) > 10 else ""
	except Exception:
		return False
	return tip == 1 and fel not in (2, 10) and not cale


def _eRadio(ref):
	try:
		parti = ref.toString().split(":")
		return int(parti[0]) == 1 and int(parti[2], 16) in (2, 10)
	except Exception:
		return False


def _lucratorPlaca():
	if _STARE["placa"] is None:
		_STARE["placa"] = LucratorPlaca(jurnal=_jurnal)
	return _STARE["placa"]


def actualizeazaPlaca(setari=None, pornit=None, fortat=False):
	"""Card equalizer: set with effective bands when equalizer is on, "via card" option is chosen, and a TV channel from
	tuner is running (not in standby); otherwise off. Writes are done by the Worker thread."""
	if not placaExista():
		return
	from Components.config import config
	c = config.hds_egalizator
	setari = setari if setari is not None else (_STARE["proba"] or setariEfective(postAcum()[0]))
	pornit = c.pornit.value if pornit is None else pornit
	prin = _prinPlaca(setari)
	rezerva = not prin and _rezervaPlaca(setari)
	pus = bool(pornit and (prin or rezerva) and _tvDirect() and not _STARE["standby"])
	l = _lucratorPlaca()
	if not pus and ((l.scris in (None, "nimic") and not l.are_cerere) or (l.are_cerere and l.dorit == "curata")):
		# already off, never set, or startup cleanup still pending (it decides if anything needs to be turned off):
		# with option on No, the card receives no writes
		return
	if pus and rezerva:
		l.cere(peqBenzi(setari["benzi"]), fortat=fortat, rezerva=True)
	else:
		l.cere(peqBenzi(setari["benzi"]) if pus else None, fortat=fortat)


def renuntaLaProba():
	"""Screen or web discards unsaved test: card equalizer reverts to saved settings."""
	_STARE["proba"] = None
	actualizeazaPlaca()


def _laStandby(intra):
	_STARE["standby"] = bool(intra)
	actualizeazaPlaca()


def aplica(cheie=None, faraPost=False):
	"""Put the current channel settings (or `cheie`) and "on" into the engine. Called at boot, at evStart, and
	after any change."""
	initConfig()
	m = motor()
	if m is None:
		return False
	_legaMotorul(m)
	if cheie is None and not faraPost:
		cheie = postAcum()[0]
	from Components.config import config
	_STARE["proba"] = None
	trimiteLaMotor(setariEfective(cheie), m)
	m.setPornit(_pornitMotor(config.hds_egalizator.pornit.value))
	actualizeazaPlaca(setariEfective(cheie))
	return True


# ---------------------------------------------------------------- changes (screen and web)

def seteaza(pornit=None, presetare_=None, benzi=None, noapte=None, nivel=None, pePost=None, volum=None, placa=None,
		salveaza=True, cheie=None, tv=None, potrivireTv=None, salveazaManual=False, efect=None, tvPlaca=None):
	"""Change settings; what is not given remains. `pePost` True = settings are kept for the current channel (key),
	False = channel forgets its settings (global ones apply). A preset sets bands and Night; manually set bands
	make the preset "manual" (or the matching preset). -> effective settings afterwards."""
	initConfig()
	from Components.config import config, configfile
	c = config.hds_egalizator
	if cheie is None:
		cheie = postAcum()[0]
	mem = memorie()
	peste_post = mem.ia(cheie) is not None if cheie else False
	if pePost is not None and cheie:
		peste_post = bool(pePost)
	# on No, it starts from common settings: channel's do not become everyone's (only what is given here)
	s = setariGlobale() if (pePost is False and cheie) else setariEfective(cheie)
	s.pop("pe_post", None)
	# Before changing the preset, a manual setting from the old format is also retained.
	manual = reglajManual(peste_post, cheie)
	if presetare_ == MANUAL and benzi is None:
		s.update(presetare=MANUAL, benzi=list(manual["benzi"]), noapte=manual["noapte"], nivel=manual["nivel"], efect=manual["efect"])
	if presetare_ is not None and presetare(presetare_):
		p = presetare(presetare_)
		s["presetare"] = p[0]
		s["benzi"] = list(p[2])
		s["noapte"] = bool(p[3])
		s["efect"] = "fara"
	if benzi is not None:
		s["benzi"] = [limiteaza(x, DB_MIN, DB_MAX) for x in list(benzi)[:BENZI]] + [0] * max(0, BENZI - len(benzi))
		s["presetare"] = presetareDupaBenzi(s["benzi"], s["noapte"])
	if noapte is not None:
		s["noapte"] = bool(noapte)
		s["presetare"] = presetareDupaBenzi(s["benzi"], s["noapte"])
	if nivel is not None:
		s["nivel"] = limiteaza(nivel, NIVEL_MIN, NIVEL_MAX)
	if efect is not None:
		nou = curataEfect(efect)
		if nou != s["efect"]:
			s["presetare"] = MANUAL
		s["efect"] = nou
	# A chosen effect remains a Manual setting even after moving a band.
	if s["efect"] != "fara":
		s["presetare"] = MANUAL
	if salveazaManual or (presetare_ == MANUAL and benzi is not None):
		s["presetare"] = MANUAL
	if salveazaManual or (s["presetare"] == MANUAL and (benzi is not None or noapte is not None or nivel is not None or efect is not None)):
		manual = {k: s[k] for k in ("presetare", "benzi", "noapte", "nivel", "efect")}
	if pornit is not None:
		c.pornit.value = bool(pornit)
	if volum is not None and volum in VOLUM_ALEGERI:
		c.volum.value = volum
	if placa is not None:
		placa = placa.strip()
		if placa and len(placa) <= 64 and all(ch.isalnum() or ch in ":,_-." for ch in placa):
			c.placa.value = placa
	if tv is not None:
		c.tv.value = bool(tv)
	if tvPlaca is not None:
		c.tv_placa.value = bool(tvPlaca)
	if potrivireTv is not None:
		p = limiteaza(potrivireTv, POTRIVIRE_TV_MIN, POTRIVIRE_TV_MAX)
		c.potrivire_tv.value = str(p - p % POTRIVIRE_TV_PAS if p >= 0 else -((-p) - (-p) % POTRIVIRE_TV_PAS))
	if peste_post and cheie:
		s["manual"] = manual
		mem.pune(cheie, s)
	else:
		if cheie and pePost is False:
			mem.sterge(cheie)
		c.presetare.value = s["presetare"]
		c.benzi.value = textDinBenzi(s["benzi"])
		c.noapte.value = s["noapte"]
		c.nivel.value = str(s["nivel"])
		c.efect.value = s["efect"]
		c.manual.value = json.dumps(manual, ensure_ascii=False, sort_keys=True)
	if salveaza:
		for el in (c.pornit, c.presetare, c.benzi, c.noapte, c.nivel, c.efect, c.manual, c.volum, c.placa, c.tv, c.potrivire_tv,
				c.tv_placa):
			el.save()
		configfile.save()
		_scrieMaiTarziu()
	_STARE["proba"] = None
	m = motor()
	if m is not None:
		_legaMotorul(m)
		trimiteLaMotor(s, m)
		m.setPornit(_pornitMotor(c.pornit.value))
	actualizeazaPlaca(s)
	rez = dict(s)
	rez["pe_post"] = bool(peste_post and cheie)
	return rez


def incearca(benzi=None, noapte=None, nivel=None, presetare_=None, pornit=None, pePost=None, efect=None, tv=None,
		tvPlaca=None):
	"""For listening only (screen and web, while adjusting): engine receives values, nothing is saved.
	tv: equalizer for TV channels too (TV channels box on screen), all for listening only."""
	m = motor()
	if m is None:
		return
	_legaMotorul(m)
	s = setariEfective(postAcum()[0])
	if presetare_ == MANUAL:
		s.update(reglajManual(s["pe_post"] if pePost is None else pePost))
	if presetare_ is not None and presetare(presetare_):
		p = presetare(presetare_)
		s["benzi"], s["noapte"] = list(p[2]), bool(p[3])
		s["efect"] = "fara"
	if benzi is not None:
		s["benzi"] = list(benzi)
	if noapte is not None:
		s["noapte"] = bool(noapte)
	if nivel is not None:
		s["nivel"] = nivel
	if efect is not None:
		s["efect"] = curataEfect(efect)
	if tv is not None:
		s["tv"] = bool(tv)
	if tvPlaca is not None:
		s["tv_placa"] = bool(tvPlaca)
	_STARE["proba"] = s
	trimiteLaMotor(s, m)
	if pornit is not None:
		m.setPornit(_pornitMotor(pornit))
	from Components.config import config
	actualizeazaPlaca(s, config.hds_egalizator.pornit.value if pornit is None else pornit)


def pornesteOpreste(pornit):
	"""Only "on" (saved), e.g., from the button on the radio screen."""
	return seteaza(pornit=bool(pornit))


def _scrieMaiTarziu():
	"""Channel file is written after PAUZA_SCRIERE_S, via an enigma2 clock (on PC: immediately, at scrieAcum)."""
	try:
		from enigma import eTimer
	except ImportError:
		return
	if _STARE["ceas"] is None:
		_STARE["ceas"] = eTimer()
		_STARE["ceas"].callback.append(_laCeas)
	_STARE["ceas"].start(int(PAUZA_SCRIERE_S * 1000) + 100, True)


def _laCeas():
	mem = memorie()
	if not mem.scrieDaca():
		if mem.de_scris_la is not None:
			_scrieMaiTarziu()


def scrieAcum():
	return memorie().scrieDaca(fortat=True)


# ---------------------------------------------------------------- state in words

def _felPistei():
	try:
		import NavigationInstance
		service = NavigationInstance.instance.getCurrentService()
	except Exception:
		service = None
	if service is None:
		return None, None
	try:
		from Components import HdsSunet
		s = HdsSunet.stare(service=service)
		return s.get("format"), s.get("trimis")
	except Exception:
		return None, None


def felPistei():
	"""(format, sent to soundbar) of the current track. HdsSunet.stare reads /proc/stb/audio: here at most once
	every FEL_MAX_S on the same service (service change and evUpdatedInfo request it again)."""
	ref = _refAcum()
	try:
		text = ref.toString() if ref is not None else None
	except Exception:
		text = None
	acum = time.time()
	if text is not None and _FEL["ref"] == text and 0 <= acum - _FEL["t"] < FEL_MAX_S:
		return _FEL["val"]
	val = _felPistei()
	_FEL.update(ref=text, t=acum, val=val)
	return val


def stareMotor():
	m = motor()
	if m is None:
		return None
	try:
		return m.stare()
	except Exception as e:
		_jurnal("starea motorului: %s" % e)
		return None


def _textStare(st=None, format_pistei=None, trimis=None):
	"""-> (big text, good: True/False/None, small technical detail). `st` = stareMotor() (or None: without engine)."""
	if st is None:
		return _t(TEXTE_POST["fara-motor"]), None, u""
	post = st.get("post") or "nimic"
	# an AAC channel without decoder (direct, or as reason for returning to card): same text; a reason left from an old
	# attempt next to "running" state does not bring it. Until 0.8.0 the text said it was for licensing reasons: with the
	# decision for 0.8.0 (full AAC, with HE-AAC) the decoder comes with the image's FFmpeg, so the channel remains on the
	# card only when the receiver really lacks the decoder (old image).
	if post == "fara-decodor-aac" or (st.get("motiv") == "fara-decodor-aac" and (post == "esuat" or st.get("stare") == "eroare")):
		return _t(TEXT_ESUAT) % textMotiv("fara-decodor-aac"), False, u""
	stare = st.get("stare") or "oprit"
	if post in ("da", "proba"):
		if stare == "merge" and st.get("sesiune_tv") and st.get("preluat") == 0:
			return _t(TEXT_TV_PE_PLACA), None, detaliuTehnic(st)
		if stare == "merge":
			sunet = st.get("codec") or u"MPEG"
			if st.get("debit"):
				sunet += u", " + (_t(TEXT_DEBIT_CAM) % st.get("debit") if st.get("debit_aprox") else u"%d kbit/s" % st.get("debit"))
			if post == "proba":
				text = TEXT_PROBA if st.get("pornit", 1) else TEXT_PROBA_OPRIT
			else:
				text = TEXT_MERGE
			return _t(text) % sunet, True, detaliuTehnic(st)
		if stare == "fara-date":
			return _t(TEXT_FARA_DATE), False, detaliuTehnic(st)
		if stare == "eroare":
			return _t(TEXT_ESUAT) % textMotiv(st.get("motiv")), False, u""
		return _t(TEXT_PORNESTE), None, u""
	if post == "esuat":
		return _t(TEXT_ESUAT) % textMotiv(st.get("motiv")), False, u""
	if post == "format":
		if trimis:
			return _t(TEXTE_POST["trecere"]), False, u""
		return _t(TEXTE_POST["format"]) % (format_pistei or u"AC3"), False, u""
	text = TEXTE_POST.get(post)
	if text is None:
		return _t(TEXT_ESUAT) % _t(MOTIV_NECUNOSCUT), False, u""
	return _t(text), (None if post in ("oprit", "nimic", "pauza") else False), u""


def _infoServiciu():
	try:
		import NavigationInstance
		service = NavigationInstance.instance.getCurrentService()
		return service.info() if service is not None else None
	except Exception:
		return None


def canalCodatFaraAcces(st=None):
	"""The current TV channel from the tuner is scrambled and not descrambled now: the engine got no audio data from it
	and there is no picture either. With a picture it is never said (software descrambling feeds the decoder, not the
	engine's PES filter). sIsCrypted is 1 only after the PMT (-1 = not known yet, 0 = free): only 1 counts."""
	st = st or {}
	if st.get("stare") == "merge" or not (st.get("motiv") == "fara-date-la-pornire" or st.get("stare") == "fara-date"):
		return False
	if not _tvDirect():
		return False
	info = _infoServiciu()
	if info is None:
		return False
	try:
		from enigma import iServiceInformation
		if info.getInfo(iServiceInformation.sIsCrypted) != 1:
			return False
		return info.getInfo(iServiceInformation.sVideoWidth) <= 0
	except Exception:
		return False


def _rezervaActiva():
	"""Board fallback written and read back identical on a TV channel from the tuner, with the equalizer on."""
	try:
		from Components.config import config
		if not (config.hds_egalizator.pornit.value and _rezervaPlaca(_STARE["proba"]) and _tvDirect()
				and not _STARE["standby"]):
			return False
	except Exception:
		return False
	l = _STARE["placa"]
	return bool(l is not None and l.ok and l.scris not in (None, "nimic", "curata"))


def textStare(st=None, format_pistei=None, trimis=None):
	st_ = stareMotor() if st is None else st
	if st_ and st_.get("post") in (None, "nimic", "tv") and (st_.get("pornit") in (False, 0)):
		return _t("The equalizer is off. Sound plays as usual."), None, u""
	if st_ and st_.get("post") == "tv" and _prinPlacaActiv():
		return _t(TEXT_PRIN_PLACA), True, u""
	if st_ and st_.get("post") in ("da", "esuat") and canalCodatFaraAcces(st_):
		return _t(TEXT_CODAT), False, u""
	if st_ and st_.get("post") in ("esuat", "tv-oprit-pornire") and _rezervaActiva():
		return _t(TEXT_PLACA_REZERVA), True, u""
	text, bine, detaliu = _textStare(st, format_pistei, trimis)
	if bine is not True:
		text += u" " + (_t("Special effects are inactive for this playback.") if st_ and st_.get("post") in (None, "nimic", "tv")
			else _t("Efectele speciale nu se aud aici."))
	return text, bine, detaliu


def textMotiv(motiv):
	"""Reason for returning to the card, in words (raw code remains only in "Raw text")."""
	return _t(TEXTE_MOTIV.get(motiv) or MOTIV_NECUNOSCUT)


def _prinPlacaActiv():
	"""Equalizer on, "via card" option chosen (or tried on screen), and a TV channel from tuner: TV audio is equalized
	by the card."""
	try:
		from Components.config import config
		return bool(config.hds_egalizator.pornit.value and _prinPlaca(_STARE["proba"]) and _tvDirect())
	except Exception:
		return False


def avertizareTv(st=None):
	"""Same explanation on TV and in web, without changing the user's choice."""
	st = stareMotor() if st is None else st
	if st and st.get("tv_oprit_pornire") and _rezervaActiva():
		return ""  # the status text already says that the board equalizes TV now
	if st and st.get("tv_oprit_pornire"):
		return _t("Sunetul TV a revenit pe placa de sunet după o întrerupere a egalizatorului. Pentru a evita alte întreruperi, proba rămâne oprită până la repornirea interfeței. Setările tale sunt păstrate.")
	if st and st.get("tv_de_proba"):
		return _t("Pe acest model, egalizatorul la TV este de probă. La primul eșec, sunetul revine imediat pe placa de sunet și proba se oprește până la repornirea interfeței.")
	return ""


def _virgula(v, zecimale=1):
	return (u"%%.%df" % zecimale % v).replace(".", ",")


def detaliuTehnic(st):
	"""Small row under text: where it decodes, sampling, processor, delay (without element names)."""
	parti = []
	if st.get("decodor"):
		parti.append(_t("decodat în procesor"))
	if st.get("esantionare"):
		parti.append(u"%s kHz" % _virgula(st.get("esantionare") / 1000.0, 1).replace(",0", ""))
	if st.get("procesor") is not None:
		parti.append(_t("procesor %s%% dintr-un nucleu") % _virgula(st.get("procesor", 0.0)))
	if st.get("tampon_ms"):
		parti.append(_t("întârziere %d ms") % int(st.get("tampon_ms", 0) + 100))
	return u", ".join(parti)


# user-friendly names of GStreamer elements (raw ones remain in "Raw text")
NUME_DECODOR = {"mpg123audiodec": N_("decodor MPEG audio"), "avdec_mp2float": N_("decodor MPEG audio"), "faad": N_("decodor AAC"),
	"avdec_aac": N_("decodor AAC"), "avdec_aac_latm": N_("decodor AAC"), "fdkaacdec": N_("decodor AAC")}
NUME_STARE = {"oprit": N_("Oprit"), "porneste": N_("Pornește"), "merge": N_("Merge"), "fara-date": N_("Așteaptă sunet de la post"),
	"eroare": N_("Sunetul s-a întors pe placa de sunet"), "proba-gata": N_("Proba s-a terminat")}


def _nr(v, zecimale=1):
	return _virgula(v, zecimale).replace("-", u"−")


def randuriTehnice(st, posturi_tinute=0):
	"""Technical data for web, translated upon reading: [label, value], in words and units."""
	m = st or {}
	rez = []

	def rand(eticheta, valoare):
		if valoare not in (None, u"", ""):
			rez.append([eticheta, valoare])
	stare = m.get("stare")
	rand(_t("Starea"), _t(NUME_STARE[stare]) if stare in NUME_STARE else stare)
	if stare == "eroare" and m.get("motiv"):
		rand(_t("De ce"), textMotiv(m.get("motiv")))
	if m.get("codec"):
		debit = u""
		if m.get("debit"):
			debit = (_t(", cam %d kbit/s") if m.get("debit_aprox") else _t(", %d kbit/s")) % m.get("debit")
		rand(_t("Sunetul postului"), m.get("codec") + debit)
	if m.get("decodor"):
		rand(_t("Decodorul"), _t(NUME_DECODOR.get(m.get("decodor"), N_("decodor audio"))) +
			(_t(", cadrele LATM trecute prin ADTS") if m.get("latm_prin_adts") else u""))
	if m.get("esantionare"):
		canale = m.get("canale") or 0
		rand(_t("Eșantionarea"), u"%s kHz, %s" % (_virgula(m["esantionare"] / 1000.0, 1).replace(",0", ""),
			_t("mono") if canale == 1 else (_t("stereo") if canale == 2 else _t("%d canale") % canale)))
	if m.get("procesor") is not None:
		rand(_t("Procesorul folosit"), _t("%s%% dintr-un nucleu") % _nr(m.get("procesor", 0.0)))
	if m.get("tampon_ms"):
		rand(_t("Tamponul din fața plăcii"), u"%d ms" % int(round(m["tampon_ms"])))
	if m.get("abatere_ppm") is not None and m.get("codec"):
		rand(_t("Potrivirea ceasului"), _t("%s milionimi") % _nr(m["abatere_ppm"], 0))
	if m.get("goluri") is not None and m.get("codec"):
		rand(_t("Goluri de sunet"), u"%d" % m["goluri"])
	if m.get("castig_inainte_db") is not None and m.get("codec"):
		rand(_t("Câștigul scăzut înainte"), u"%s dB" % _nr(m["castig_inainte_db"]))
	iesire = m.get("iesire") or u""
	if iesire == u"alsa:default":
		rand(_t("Ieșirea"), _t("placa de sunet a receptorului"))
	elif iesire.startswith(u"alsa:"):
		rand(_t("Ieșirea"), _t("placa de sunet „%s” (probă)") % iesire[5:])
	elif iesire.startswith(u"wav:"):
		rand(_t("Ieșirea"), _t("fișier WAV (probă)"))
	if m.get("sesiune_tv"):
		rand(_t("Sincronul cu imaginea"), u"%s ms" % _nr(m.get("sincron_tv_ms", 0.0), 0))
		if m.get("ceas_imagine_sursa") == "placa":
			# HiSilicon: image clock shown from board sync; decoder PTS remains for comparison only.
			rand(_t("Ceasul imaginii"), _t("din sincronul plăcii, în ms") if m.get("ceas_imagine") else _t("încă necitit"))
			if m.get("ceas_decodor_fata_de_placa_ms") is not None:
				rand(_t("PTS-ul decodorului față de imagine"), u"%s ms" % _nr(m["ceas_decodor_fata_de_placa_ms"], 0))
		else:
			rand(_t("Ceasul imaginii"), _t({1: N_("citit de la decodor, în ms"), 90: N_("citit de la decodor, la 90 kHz")}.get(
				m.get("ceas_imagine"), N_("încă necitit"))))
		rand(_t("Tăceri și aruncări la potrivire"), u"%d, %d" % (m.get("taceri_tv", 0), m.get("aruncari_tv", 0)))
	if m.get("ceas_tv"):
		rand(_t("Ceasul imaginii la TV (STC)"), _t({u"da": N_("driverul îl dă"), u"nu": N_("driverul nu îl dă")}.get(
			m["ceas_tv"], N_("nu s-a putut citi"))))
	rand(_t("Posturi cu reglaje proprii"), u"%d" % (posturi_tinute or 0))
	return rez


def stareCompleta():
	"""Everything shown on screen and web: effective and current settings, channel, text, motor status."""
	initConfig()
	from Components.config import config
	c = config.hds_egalizator
	cheie, nume, ref = postAcum()
	from Components.HdsRadioDate import ref_publica
	ref = ref_publica(ref)
	s = setariEfective(cheie)
	st = stareMotor()
	fmt, trimis = (None, None)
	if st is not None and st.get("post") == "format":
		fmt, trimis = felPistei()
	text, bine, detaliu = textStare(st, fmt, trimis)
	decodoare = None
	m = motor()
	if m is not None:
		try:
			decodoare = m.decodoare()
		except Exception:
			decodoare = None
	g = setariGlobale()
	tinute = memorie().numar()
	return {
		"pornit": bool(c.pornit.value), "presetare": s["presetare"], "nume_presetare": numePresetare(s["presetare"]),
		"benzi": s["benzi"], "noapte": s["noapte"], "nivel": s["nivel"], "pe_post": s["pe_post"],
		"efect": s["efect"], "nume_efect": numeEfect(s["efect"]), "efecte": numeEfecte(),
		"manual": reglajManual(s["pe_post"], cheie), "manual_global": reglajManual(False),
		"globale": {"presetare": g["presetare"], "benzi": g["benzi"], "noapte": g["noapte"], "nivel": g["nivel"], "efect": g["efect"]},
		"volum": c.volum.value, "placa": c.placa.value, "tv": bool(c.tv.value),
		"tv_placa": bool(c.tv_placa.value), "placa_peq": placaExista(),
		"potrivire_tv": limiteaza(c.potrivire_tv.value, POTRIVIRE_TV_MIN, POTRIVIRE_TV_MAX),
		"post": {"cheie": cheie, "nume": nume, "ref": ref},
		"text": text, "bine": bine, "detaliu": detaliu, "motor": st, "decodoare": decodoare,
		"avertizare_tv": avertizareTv(st),
		"tehnic": randuriTehnice(st, tinute), "posturi_tinute": tinute,
	}


CASETE = 6


def geometriePanzei(W, H):
	"""Layout of the drawing from the Equalizer screen (Screens/HdsEgalizator.py) on a W x H canvas: top boxes, columns,
	value row (top .. top + h_text) and label row (y_eticheta .. H). The round button (radius) sits between them and at
	the ends of the bands (-24 / +18 dB) and Level (-12 / +12 dB) does not enter the texts."""
	mare = H >= 500
	g = {"mare": mare, "f_mic": 24 if mare else 17, "f_val": 30 if mare else 20, "f_eticheta": 26 if mare else 18,
		"f_bold": 26 if mare else 18, "h_caseta": 84 if mare else 60, "spatiu": 16, "raza": 17 if mare else 12,
		"w_scala": 84 if mare else 56, "h_text": 40 if mare else 28}
	# six boxes: Equalizer, Preset, Manual adjustment, For this channel, Special effects, On TV channels
	g["w_caseta"] = (W - (CASETE - 1) * g["spatiu"]) // CASETE
	g["sus"] = g["h_caseta"] + (24 if mare else 14)
	g["w_col"] = (W - g["w_scala"]) // (BENZI + 1)
	g["y_sus"] = g["sus"] + g["h_text"] + g["raza"] + 4
	g["y_eticheta"] = H - g["h_text"]
	g["y_jos"] = g["y_eticheta"] - g["raza"] - 4
	inalt = g["y_jos"] - g["y_sus"]
	g["y_zero"] = g["y_sus"] + int(round(inalt / 2.0))
	g["y_nivel_zero"] = g["y_zero"]
	return g


def pozitieDb(g, db, nivel=False):
	"""Both scales share zero; each half spans its own positive or negative range."""
	low, high = (NIVEL_MIN, NIVEL_MAX) if nivel else (DB_MIN, DB_MAX)
	db = max(low, min(high, db))
	zero = g["y_zero"]
	if db >= 0:
		return zero - int(round(db * (zero - g["y_sus"]) / float(high)))
	return zero + int(round(db * (g["y_jos"] - zero) / float(low)))


# ---------------------------------------------------------------- startup and events

def asculta(functie):
	"""function(code) on every motor status change (1 running, 2 stopped, 3 back to board, 4 no data, 5 test ready, 6
	TV channel: audio switched from board to equalizer)."""
	if functie not in _STARE["ascultatori"]:
		_STARE["ascultatori"].append(functie)


def nuMaiAsculta(functie):
	if functie in _STARE["ascultatori"]:
		_STARE["ascultatori"].remove(functie)


def _laSchimbareMotor(cod):
	if cod == 3:
		st = stareMotor() or {}
		codat = st.get("motiv") == "fara-date-la-pornire" and canalCodatFaraAcces(st)
		_jurnal("sunetul s-a intors pe placa: %s%s" % (st.get("motiv"), " (canal codat, nedecodat acum)" if codat else ""))
		if st.get("motiv") == "tv-fara-ceas":
			_verificaPlacaMuta()
		if st.get("tv_oprit_pornire") and not _STARE["tv_oprit"]:
			# the engine leaves TV to the board until the interface restarts: the board equalizer takes the bands
			_STARE["tv_oprit"] = True
			if placaExista():
				_jurnal("egalizatorul placii preia canalele TV pana la repornirea interfetei")
			actualizeazaPlaca()
	for f in list(_STARE["ascultatori"]):
		try:
			f(cod)
		except Exception as e:
			_jurnal("ascultator: %s" % e)


def _verificaPlacaMuta():
	"""After tv-no-clock on HiSilicon: if the image runs after one second but the board audio does not (board lost
	track while ALSA was open), the service restarts, only once for the same channel. Board sync reading is done by a
	thread; the interface thread only starts the service."""
	if not placaExista():
		return
	ref = _refAcum()
	if ref is None:
		return
	text = ref.toString()
	if _STARE["repornit_ref"] == text:
		return
	import threading
	rez = {}

	def citeste():
		# image may start only after a few hundred ms: wait up to 5 s; board is muted only if after another
		# second its audio is still missing (a normal audio startup is not considered board muted)
		for _i in range(10):
			time.sleep(0.5)
			if peqPlacaMuta():
				time.sleep(1.0)
				rez["muta"] = peqPlacaMuta()
				return
		rez["muta"] = False

	fir = threading.Thread(target=citeste, name="hds-egal-muta")
	fir.daemon = True
	fir.start()
	try:
		from enigma import eTimer
	except ImportError:
		return
	ceas = eTimer()

	def laCeas():
		if fir.is_alive():
			ceas.start(200, True)
			return
		_STARE["verifica_muta"] = None
		r = _refAcum()
		if not rez.get("muta") or r is None or r.toString() != text:
			return
		_STARE["repornit_ref"] = text
		_jurnal("placa a ramas fara sunet dupa tv-fara-ceas: canalul porneste din nou, o data")
		try:
			import NavigationInstance
			NavigationInstance.instance.playService(r, checkParentalControl=False, forceRestart=True)
		except Exception as e:
			_jurnal("pornirea din nou a canalului: %s" % e)

	ceas.callback.append(laCeas)
	_STARE["verifica_muta"] = ceas
	ceas.start(1000, True)


def _legaMotorul(m):
	if _STARE["legat_motor"]:
		return
	try:
		m.schimbare.get().append(_laSchimbareMotor)
		_STARE["legat_motor"] = True
	except Exception as e:
		_jurnal("semnalul motorului: %s" % e)


def _laEveniment(ev):
	"""At the start of each service (before the PMT chooses the track), the engine receives the channel settings.
	At evStart and evUpdatedInfo, the track type is read again (felPistei)."""
	try:
		from enigma import iPlayableService
		if ev in (iPlayableService.evStart, getattr(iPlayableService, "evUpdatedInfo", iPlayableService.evStart)):
			_FEL["ref"] = None
		if ev != iPlayableService.evStart:
			return
	except Exception:
		return
	try:
		cheie = postAcum()[0]
		if cheie != _STARE["post"]:
			_STARE["post"] = cheie
			m = motor()
			if m is not None:
				trimiteLaMotor(setariEfective(cheie), m)
		ref = _refAcum()
		if ref is not None and _STARE["repornit_ref"] not in (None, ref.toString()):
			_STARE["repornit_ref"] = None
		# radio -> TV: radio ALSA closes only after the board decoder has received the TV channel (measured on SF8008); without the
		# second board track, the channel would remain muted, so the board is checked on the first TV channel after radio.
		din_radio = _STARE.get("ultim_radio")
		_STARE["ultim_radio"] = bool(ref is not None and _eRadio(ref))
		if din_radio and _tvDirect(ref):
			from Components.config import config
			if config.hds_egalizator.pornit.value:
				_verificaPlacaMuta()
		# at each new service, rewritten (board is not allowed to carry anything from the previous service)
		actualizeazaPlaca(setariEfective(cheie), fortat=True)
	except Exception as e:
		_jurnal("la pornirea serviciului: %s" % e)


def _legaNavigarea():
	try:
		import NavigationInstance
		nav = NavigationInstance.instance
	except Exception:
		nav = None
	if nav is not None:
		if _laEveniment not in nav.event:
			nav.event.append(_laEveniment)
		_STARE["nav"] = nav
		return
	_STARE["incercari"] += 1
	if _STARE["incercari"] < 90 and _STARE.get("ceas_nav") is not None:
		_STARE["ceas_nav"].start(2000, True)


def _laIntrareStandby(_cfg=None):
	"""On standby entry the board equalizer stops; on exit (Standby.onClose) it is set again."""
	_laStandby(True)
	try:
		import Screens.Standby
		inst = Screens.Standby.inStandby
		if inst is not None and _laIesireStandby not in inst.onClose:
			inst.onClose.append(_laIesireStandby)
	except Exception:
		pass


def _laIesireStandby():
	_laStandby(False)


def porneste():
	"""At interface startup (after config and before the first service): settings in motor, link to services."""
	if _STARE["pornit"]:
		return
	_STARE["pornit"] = True
	initConfig()
	if placaExista():
		# at interface startup the board equalizer is zeroed (to avoid remaining set after a crash)
		_lucratorPlaca().curataLaPornire()
		try:
			from Components.config import config
			config.misc.standbyCounter.addNotifier(_laIntrareStandby, initial_call=False)
		except Exception as e:
			_jurnal("standby: %s" % e)
	aplica(faraPost=True)
	try:
		from enigma import eTimer
		_STARE["ceas_nav"] = eTimer()
		_STARE["ceas_nav"].callback.append(_legaNavigarea)
		_legaNavigarea()
	except ImportError:
		pass

# Startup durations separate CPU waiting, without private texts or arguments.
try:
	from Components.HdsMasuraTema import instaleazaMasuratori as _hdsLeagaMasuratori
except ImportError:
	pass
else:
	_hdsLeagaMasuratori(globals(), ['motor', 'cascaPrinMotor', 'peqExista'])
