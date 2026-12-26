# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Un singur canal de redare pentru subtitrări, cititor și mostre."""
from collections import OrderedDict, deque
import os
import re
import subprocess
import threading
import time
import unicodedata

from Components import HdsDublajAudio as A, HdsDublajPiper as P

# "auto" (Eduard 21.12): the best voice for what is read, alegeVocea()
MOTOARE = ("auto", "google_gratuit", "edge", "paul", "piper", "casa", "gemini", "elevenlabs", "openai", "azure", "google")
FARA_CHEIE = MOTOARE[:6]
CAMPURI = ("activ", "vizibil", "motor", "voce", "viteza", "volum_voce", "ton", "volum", "personaje", "regiune", "identificator", "server")
_instanta = None
_chei = None
_lacat = threading.Lock()
_versiune = 0
_eroare = ""
_ocr = None
_scrieri = {}
OPRIRE_APLAY_S = 2.0


def opresteAplay(proces, asteapta=True):
	"""VPR1912A: aplay is stopped with SIGTERM, never with SIGKILL first. aplay handles SIGTERM and closes the sound
	device itself. Killed with SIGKILL while another sound call held the driver lock (a volume change from enigma2), the
	HiSilicon driver skipped freeing its track ("HI_DRV_AO_Track_Destroy: lock g_AoMutex failed"); after enough of them
	no track could be made and sound and picture stopped (Viper 4K V20: 18 failures in 12 SIGKILL stops, 0 in 12
	SIGTERM stops). SIGKILL stays only for an aplay still alive OPRIRE_APLAY_S after SIGTERM. Without asteapta (main
	thread) the wait runs on a short daemon thread."""
	if proces is None or proces.poll() is not None:
		return
	try:
		getattr(proces, "terminate", proces.kill)()
	except OSError:
		return

	def asteaptaSfarsitul():
		try:
			proces.wait(OPRIRE_APLAY_S)
		except subprocess.TimeoutExpired:
			try:
				proces.kill()
				proces.wait(OPRIRE_APLAY_S)
			except (OSError, subprocess.TimeoutExpired):
				pass
		except OSError:
			pass
	if asteapta:
		asteaptaSfarsitul()
	else:
		threading.Thread(target=asteaptaSfarsitul, name="HdsDublajAplay", daemon=True).start()


def nume():
	return dict(zip(MOTOARE, (_("Automată"), _("Google, fără cheie"), _("Microsoft gratuit"), _("Paul, pe receptor"), _("Piper pe receptor"), _("Calculatorul din casă"),
		"Gemini TTS", "ElevenLabs", "OpenAI", "Azure", "Google Cloud")))


def etichete():
	return dict(zip(CAMPURI, (_("Dublaj vocal"), _("Arată subtitrarea pe ecran"), _("Serviciu de voce"),
		_("Voce"), _("Viteza vocii (%)"), _("Volumul vocii (%)"), _("Tonul vocii"), _("Volumul canalului sub voce (100% = neschimbat)"),
		_("Schimbă vocea după personaj"), _("Regiunea Azure"), _("Alt ID de voce ElevenLabs"), _("Server de voce în rețeaua casei"))))


def nota(motor):
	"""the note under the settings: where the text goes, and that the sound is stereo while the dubbing is on"""
	text = _nota(motor)
	from Components.AVSwitch import AUDIO_CHOICES
	return text + " " + _("Cât e pornit dublajul, sunetul iese stereo, de la următorul canal sau film.") if "downmix" in (AUDIO_CHOICES.get("ac3") or ()) else text


def _nota(motor):
	if motor == "auto":
		text = _("Alege singură vocea: %s la filme și la canalele cu imaginea întârziată, Google la canalele fără întârziere.") % numeScurt(alegeVocea(
			{"motor": "auto"}, True)["voce"])
		return text + " " + _("Fără internet citește Paul, vocea de pe receptor.") if _limba() == "ro" else text
	if motor == "piper":
		text = _("Vocea se generează pe receptor, fără internet. Instalează vocea o singură dată, cu internet.")
		return text if P.pc() else text + " " + _("Pe receptor, vocea Piper are nevoie de timp: citește filmele la care replicile se pot pregăti dinainte, iar pe canale citește Paul.")
	if motor == "paul":
		from Components import HdsDublajPaul
		return _("Voce de bărbat în română, făcută chiar pe receptor, fără internet. Se instalează singură prima dată (16 MB).") + " " + HdsDublajPaul.AUTORI
	if motor == "casa":
		return _("Pornește serverul de voce HD Satelit pe calculator. Receptorul îl caută în rețeaua casei.")
	if motor == "edge":
		return _("Textul ajunge direct la Microsoft pentru citire.")
	if motor == "google_gratuit":
		return _("Textul ajunge direct la Google pentru citire. Are o singură voce, de femeie, și răspunde cel mai repede.")
	text = _("Textul ajunge la serviciul ales. Folosești cheia ta și pot exista costuri.")
	if motor == "elevenlabs":
		return (text + " " + textCont()).strip()
	return text


def textCheieAzure():
	return _("Cheia aceasta e numai pentru traducere; pentru voce trebuie o cheie Azure Speech (gratuit 500.000 de caractere pe lună).")


def etichetaCheie(motor):
	return _("Cheie Azure Speech (alta decât cea de traducere)") if motor == "azure" else _("Cheie nouă pentru serviciul ales")


VOCI_ELEVEN = tuple(zip(A.VOCI["elevenlabs"], ("Rachel", "Adam")))
CALE_VOCI = "/etc/enigma2/hdsatelit/dublaj-voci-elevenlabs.json"
_cont = {"date": None, "la": None, "lucreaza": False, "versiune": 0}


def cont(cere=True):
	"""PRP2112A: the voices and the characters used of the user's ElevenLabs account ({} until they came); asked on a thread,
	at most every 5 minutes; the voices are kept on disk, for the next opening of the settings"""
	import json
	if _cont["date"] is None:
		try:
			with open(CALE_VOCI, encoding="utf-8") as f:
				_cont["date"] = {"voci": [tuple(v) for v in json.load(f)]}
		except (OSError, ValueError, TypeError):
			_cont["date"] = {}
	acum = time.monotonic()
	if cere and not _cont["lucreaza"] and (_cont["la"] is None or acum - _cont["la"] > 300 or _cont["la"] < _cont.get("schimbat", 0)):
		_cont["lucreaza"] = True

		def lucru():
			try:
				k = cheie("elevenlabs")
				if k:
					d = A.contEleven(k)
					_cont["date"] = d
					_cont["versiune"] += 1
					try:
						with open(CALE_VOCI + ".nou", "w", encoding="utf-8") as f:
							json.dump(d["voci"], f)
						os.replace(CALE_VOCI + ".nou", CALE_VOCI)
					except OSError:
						pass
			except Exception as e:
				_jurnal("ElevenLabs account: %s" % _textEroare(e))
			finally:
				_cont["la"] = time.monotonic()
				_cont["lucreaza"] = False
		threading.Thread(target=lucru, name="HdsDublajCont", daemon=True).start()
	return _cont["date"]


def textCont():
	d = cont(False)
	if not isinstance(d.get("folosite"), int):
		return ""
	mii = lambda n: "{:,}".format(n).replace(",", ".")
	text = _("Caractere folosite luna aceasta: %s din %s.") % (mii(d["folosite"]), mii(d.get("limita") or 0))
	if d.get("reia"):
		text += " " + _("Se reia pe %s.") % time.strftime("%d.%m", time.localtime(d["reia"]))
	return text


def numeScurt(voce):
	"""ro-RO-EmilNeural -> Emil"""
	return re.sub(r"^[a-z]{2,3}-[A-Z]{2}-|(Multilingual)?Neural$", "", voce)


def voci(motor):
	if motor == "auto":
		return [("auto", _("Automată"))]
	if motor == "elevenlabs":
		fel = {"m": _("bărbat"), "f": _("femeie")}
		lista = [(i, "%s (%s)" % (n, fel[g]) if g else n) for i, n, g in cont(False).get("voci") or ()]
		lista = lista or list(VOCI_ELEVEN)
		s = setari()
		ales = s.identificator.value.strip() or (s.voce.value if s.motor.value == motor else "")
		if ales and all(ales != i for i, _n in lista):
			lista.append((ales, ales))		# an ID typed by the user
		return lista
	if motor in ("azure", "edge"):
		def numeVoce(v, i):
			fel = _("femeie") if i % 2 == 0 else _("bărbat")
			return "%s (%s, %s)" % (v[6:-6], v[:5], fel)
		return [(v, numeVoce(v, i)) for i, v in enumerate(A.EDGE)]
	if motor == "google_gratuit":
		from Components.HdsTraducereSubtitrari import numeLimba
		return [(v, "%s (%s)" % (numeLimba(v[:2]), _("femeie"))) for v in A.VOCI[motor]]
	return [(v, v) for v in A.VOCI[motor]]


def voceImplicita(motor):
	"""the voice shown when the user moves to this service"""
	if motor == "elevenlabs":
		return setari().identificator.value.strip() or voci(motor)[0][0]
	return A.VOCI[motor][0]


def tonuri():
	return [("normal", _("Normal")), ("jos", _("Mai jos")), ("mult", _("Mult mai jos, aproape de bărbat"))]


def tonImplicit(motor, voce=""):
	"""the tone of a voice nobody has set: the Romanian voice of Google is shrill as it comes (Eduard 21.12 13:00)"""
	return "jos" if motor == "google_gratuit" and (voce or voceRezerva(motor, "")).startswith("ro") else "normal"


def eBarbat(motor, voce, ton="normal"):
	"""a man's voice: in the lists women and men come in turn; Google has only a woman's, "much lower" stands for a man's"""
	if motor == "google_gratuit":
		return ton == "mult"
	if motor == "paul":
		return True
	if motor == "elevenlabs" and voce in _vociCont():
		return _vociCont()[voce] == "m"
	if motor in ("edge", "azure", "gemini", "openai", "elevenlabs") and voce in A.VOCI[motor]:
		return A.VOCI[motor].index(voce) % 2 == 1
	return "mihai" in voce or "thorsten" in voce or voce.endswith(("Standard-D", "Standard-B"))


def setari():
	from Components.config import config, ConfigSubsection, ConfigYesNo, ConfigSelection, ConfigSelectionNumber, ConfigText
	if not hasattr(config.plugins, "hdsdublaj"):
		s = config.plugins.hdsdublaj = ConfigSubsection()
		s.activ = ConfigYesNo(default=False)
		s.server = ConfigYesNo(default=False)
		s.vizibil = ConfigYesNo(default=True)
		# PRP2112A (Eduard 21.12 10:42): Google without a key first, from the factory (0.3 s a sentence); who had chosen a
		# voice while Microsoft was the factory service (never written in the settings) keeps Microsoft and the voice
		# later that day: "auto", which keeps Google for channels without delay; who chose a voice keeps it everywhere
		s.motor = ConfigSelection(list(nume().items()), default="auto")
		s.voce = ConfigSelection([v for m in MOTOARE if m not in ("azure", "casa") for v in
			(voci(m) if m != "elevenlabs" else VOCI_ELEVEN)], default=A.EDGE[0])		# voci("elevenlabs") reads these settings
		if s.motor.saved_value is None and s.voce.saved_value is not None and s.voce.value in A.EDGE:
			s.motor.value = "edge"
			s.motor.save()
		s.viteza = ConfigSelectionNumber(50, 200, 5, default=100)
		# PRP2112A (Eduard 21.12 10:20): "the sound of the channel should stay the same and the voice be heard over it,
		# louder": from the factory the channel is not turned down; who chose another value keeps it
		s.volum = ConfigSelectionNumber(0, 100, 5, default=100)
		# DUB1912A: the voice's own loudness (the film volume above is the film under the voice, not the voice)
		s.volum_voce = ConfigSelectionNumber(20, 200, 10, default=150)
		s.ton = ConfigSelection(tonuri(), default="normal")
		s.ton.save_forced = True		# written also when equal to the factory value: chosen or not is seen in valori()
		s.personaje = ConfigYesNo(default=False)
		s.regiune = ConfigText(default="westeurope", fixed_size=False)
		s.identificator = ConfigText(default="", fixed_size=False)
	return config.plugins.hdsdublaj


def valori():
	s = setari()
	d = {k: getattr(s, k).value for k in CAMPURI}
	if d["motor"] == "google_gratuit" and d["voce"] not in A.VOCI["google_gratuit"]:
		d["voce"] = voceRezerva("google_gratuit", "")		# no voice chosen: the language of the translation
	if d["motor"] == "elevenlabs" and d["identificator"].strip():
		d["voce"] = d["identificator"].strip()		# a voice of the account is kept where any other ID is
	if s.ton.saved_value is None:
		d["ton"] = tonImplicit(d["motor"], d["voce"])
	return d


def _limba():
	try:
		from Components.HdsTraducereSubtitrari import limbaTinta
		return (limbaTinta() or "")[:2]
	except Exception:
		return ""


def alegeVocea(d, din_timp=False):
	"""the settings with a real voice in them. Automatic: a cue made ahead of the picture (a film with its lines known, a channel
	whose picture waits) = the man's voice of Microsoft, which sounds best and needs 1-5 s; a channel without delay = Google,
	lower, 0.3 s; when they do not answer = Paul (lantVoce). A voice chosen by the user is used everywhere."""
	if d["motor"] != "auto":
		return d
	d = dict(d, auto=True)
	if din_timp:
		limba = _limba()
		d.update(motor="edge", voce=next((v for v in A.EDGE[1::2] if v.startswith(limba + "-")), None) or voceRezerva("edge", "", limba, barbat=True), ton="normal")
	else:
		voce = voceRezerva("google_gratuit", "")
		d.update(motor="google_gratuit", voce=voce, ton=tonImplicit("google_gratuit", voce))
	return d


def valoriVoce(din_timp=False):
	return alegeVocea(valori(), din_timp)


din_timp = False		# set by HdsFraze: its sentences are known before the picture gets to them


def imagineIntarziata():
	"""IAT2112A: the picture of this channel plays behind and its subtitle is read at the live end, so its cues are made ahead"""
	try:
		from Components import HdsPisteLimbi
		i = getattr(HdsPisteLimbi.infobarActiv(), "hdsIntarziere", None)
		return bool(i is not None and i.dinFata())
	except Exception:
		return False


def _vociCont():
	return {i: g for i, _n, g in cont(False).get("voci") or ()}


def normalizeaza(d):
	m = d["motor"]
	if m not in MOTOARE:
		raise ValueError("motor")
	if m == "elevenlabs":
		# an ID typed now is taken, else the voice picked in the list; the setting keeps it as the ID
		scris, ales = d.get("identificator", "").strip(), d["voce"] or A.VOCI[m][0]
		if scris or ales not in A.VOCI[m]:
			salvat = setari().identificator.value.strip()
			if scris and scris != salvat:
				ales = scris
			elif not scris and ales == salvat:
				ales = A.VOCI[m][0]		# the ID was deleted
		d["identificator"] = "" if ales in A.VOCI[m] else ales
		if ales not in A.VOCI[m]:
			d["voce"] = A.VOCI[m][int(_vociCont().get(ales) == "m")]
	if d["voce"] not in A.VOCI[m]:
		d["voce"] = voceRezerva(m, d["voce"]) if m == "google_gratuit" else A.VOCI[m][0]
	for k in ("activ", "vizibil", "personaje", "server"):
		d[k] = str(d[k]).lower() in ("true", "1")
	d.setdefault("volum_voce", 150)
	d.setdefault("ton", tonImplicit(m, d["voce"]))
	if d["ton"] not in A.TONURI:
		raise ValueError("ton")
	for k, lo, hi in (("viteza", 50, 200), ("volum", 0, 100), ("volum_voce", 20, 200)):
		d[k] = int(d[k])
		if not lo <= d[k] <= hi or d[k] % (10 if k == "volum_voce" else 5):
			raise ValueError(k)
	return d


def cheie(motor, noua=None):
	# Plic separat de traduceri. Slotul de serviciu propriu ține cheia ElevenLabs.
	global _chei
	if motor in FARA_CHEIE:
		return ""
	from Components.HdsTraducereSubtitrari import Chei
	with _lacat:
		if _chei is None:
			_chei = Chei("/etc/enigma2/hdsatelit/dublaj-chei.bin")
		slot = "propriu" if motor == "elevenlabs" else motor
		chei = _chei.citeste()
		if noua is not None:
			chei[slot] = noua
			if not _chei.scrie(chei, {}):
				raise IOError("key")
		return chei.get(slot, "")


# TRS1912A (Eduard 19.12 20:06): when the chosen voice service fails (limit, no right, bad key, 5xx, timeout, network,
# broken answer), the cue is read at once by the next voice service the user can use: the other voice services with a
# key (dubbing keys, and the Gemini translation key for Gemini TTS), then the free Microsoft voice. A local choice
# (Piper, the home computer) stays local. A failed service is set aside for a while, by reason: bad key / no right until
# the settings change (_versiune), a limit REZERVA_COTA_S, anything else REZERVA_TRECATOARE_S. A message only when all fail.
MOTOARE_CU_CHEIE = ("gemini", "openai", "azure", "elevenlabs", "google")
REZERVA_COTA_S = 120
REZERVA_PLATA_S = 3600
REZERVA_TRECATOARE_S = 30
# PRP2112A (Eduard 21.12 13:00: at most half a second): a chosen voice that was not ready INCET_S after its cue's turn came,
# INCET_LA_RAND cues in a row, gives its place to the fast one (Google) for INCET_PAUZA_S, then is tried again
INCET_S = 0.5
INCET_LA_RAND = 3
INCET_PAUZA_S = 600
_incet = {}			# engine -> late cues in a row
GOOGLE_PAUZA_S = 300
GOOGLE_PAUZA_SCURTA_S = 60
_tinute = {}		# engine -> (until or None = until the settings change, error, settings version)
_lacat_tinute = threading.Lock()
_jurnal_rezerva = [None]


def cheieRezerva(motor):
	"""key for `motor` as a fallback voice: the dubbing key, or for Gemini TTS also the Gemini translation key"""
	try:
		k = cheie(motor)
	except Exception:
		k = ""
	if k or motor != "gemini":
		return k
	try:
		from Components.HdsTraducereSubtitrari import chei as cheiTraducere
		return (cheiTraducere().citeste().get("gemini") or "").strip()
	except Exception:
		return ""


def _paul():
	"""the voice made on the receiver is here and can read in the language of the translation"""
	from Components import HdsDublajPaul
	return HdsDublajPaul.bun(_limba())


def _automata():
	try:
		return valori()["motor"] == "auto"
	except Exception:
		return False


def notaPaul(citeste):
	"""counts the cues read by Paul in place of a voice from the internet; from the second in a row it is told once"""
	_paul_la_rand[0] = _paul_la_rand[0] + 1 if citeste else 0
	if _paul_la_rand[0] >= 2 and _spus_paul[0] is None:
		_spus_paul[0] = True


def lantVoce(motor, cu_cheie=None, din_timp=False):
	"""voice services in order of attempt: the chosen one, the other ones with a key, then the free Microsoft voice, then
	Paul, who needs no internet; cu_cheie(motor) -> key or "" (tests). din_timp: the cue is made ahead of the picture, so a
	slow voice is good too"""
	if motor == "piper" and not din_timp and not P.pc() and _paul():
		return ["paul"]		# Piper takes 1.7 times as long as the cue lasts on Hi3798MV200: never in time on a channel
	if motor in ("piper", "casa"):
		return [motor]
	cu_cheie = cu_cheie or cheieRezerva
	lant = [motor]
	if motor == "google_gratuit":
		lant.append("edge")		# the two free voices first, no key spent when Google does not answer
	for m in MOTOARE_CU_CHEIE:
		if m != motor and cu_cheie(m):
			lant.append(m)
	for m in ("edge", "google_gratuit"):
		if m not in lant:
			lant.append(m)
	if motor != "paul" and _paul():
		lant.insert(1 if _automata() else len(lant), "paul")		# automatic: right after the voice it chose
	return lant


def _limbaVocii(voce):
	"""two-letter language of a voice name (ro-RO-AlinaNeural, ro_RO-mihai-medium, ro-RO-Standard-A), or empty"""
	m = re.match(r"([a-z]{2})[-_][A-Z]{2}", voce or "")
	return m.group(1) if m else ""


def voceRezerva(motor, voce, limba="", barbat=False):
	"""a voice of `motor` close to `voce`: the same one if `motor` has it, else one in the same language (the language of
	the translation when the chosen voice has none), a man's for a man's (barbat), else the first one"""
	voci_m = A.VOCI.get(motor) or ("",)
	if voce in voci_m:
		return voce
	if motor == "elevenlabs":
		ale_lui = _vociCont()
		return next((i for i in ale_lui if ale_lui[i] == ("m" if barbat else "f")), voci_m[int(barbat)])
	if motor in ("gemini", "openai", "elevenlabs"):
		return voci_m[int(barbat)]		# these voices speak any language
	limba = _limbaVocii(voce) or limba
	if not limba:
		try:
			from Components.HdsTraducereSubtitrari import limbaTinta
			limba = (limbaTinta() or "")[:2]
		except Exception:
			limba = ""
	bune = [v for v in voci_m if limba and v.lower().startswith(limba + "-")]
	if barbat:
		bune = [v for v in bune if eBarbat(motor, v)] or bune
	return bune[0] if bune else voci_m[0]


def noteazaIntarzierea(motor, asteptat, ceas=time.monotonic):
	"""how long the voice of `motor` was waited for after the turn of its cue; True when it gives its place now"""
	if motor == "google_gratuit" or motor in ("piper", "casa") or not _automata():
		return False		# a voice chosen by the user is kept even when it comes late
	if asteptat <= 0:
		return False		# ready before its turn: says nothing
	if asteptat <= INCET_S:
		_incet[motor] = 0
		return False
	_incet[motor] = _incet.get(motor, 0) + 1
	if _incet[motor] < INCET_LA_RAND:
		return False
	_incet[motor] = INCET_LA_RAND - 1		# after the pause one late cue is enough
	_tine(motor, "incet", ceas())
	_jurnal("the voice of %s came late %d times in a row (%.1f s): Google reads for %d minutes" % (motor, INCET_LA_RAND, asteptat,
		INCET_PAUZA_S // 60))
	return True


# without a network these come from every service; Paul then reads at once and they are asked again now and then
FARA_RETEA = frozenset(("gaierror", "ConnectionRefusedError", "ConnectionResetError", "TimeoutError", "OSError", "ClientConnectorError",
	"ClientConnectorDNSError", "CannotConnect", "ConnectionTimeoutError"))
FARA_RETEA_S = 120
_spus_paul = [None]		# None, True = to be told on the main loop, False = told
_paul_la_rand = [0]


def _durataTinerii(eroare, motor=""):
	if eroare in FARA_RETEA and _paul():
		return FARA_RETEA_S
	if eroare == "incet":
		return INCET_PAUZA_S
	if motor == "google_gratuit":
		# PRP2112A: no official address: refused, a page instead of sound or too slow -> Microsoft reads for a while, then
		# Google is tried again by itself
		return GOOGLE_PAUZA_S if eroare in ("403", "429", "audio") else GOOGLE_PAUZA_SCURTA_S
	if eroare in ("key", "401", "403"):
		return None
	if eroare == "429":
		return REZERVA_COTA_S
	if eroare == "402":
		return REZERVA_PLATA_S
	return REZERVA_TRECATOARE_S


def _tinut(motor, acum):
	with _lacat_tinute:
		t = _tinute.get(motor)
		if not t or t[2] != _versiune:
			return False
		return t[0] is None or acum < t[0]


def _tine(motor, eroare, acum):
	durata = _durataTinerii(eroare, motor)
	with _lacat_tinute:
		_tinute[motor] = (None if durata is None else acum + durata, eroare, _versiune)


def _elibereaza(motor):
	with _lacat_tinute:
		_tinute.pop(motor, None)


def _textEroare(ex):
	return str(ex.args[0]) if type(ex) is ValueError and ex.args else type(ex).__name__


def sintezaCuRezerve(motor, voce, text, speed, region, secret="", pcm=None, cu_cheie=None, ceas=time.monotonic, ton="normal", mostra=False, dupa=""):
	"""-> (pcm, "") from the first voice service that reads the cue, or (b"", error of the chosen service) when all
	fail. A sample (`secret`: a key being tried) uses only the chosen service. dupa: the service that read the first part of
	this sentence, asked first while it works"""
	pcm = pcm or A.pcm
	cu_cheie = cu_cheie or cheieRezerva
	lant = [motor] if secret else lantVoce(motor, cu_cheie)
	acum = ceas()
	# when every service is set aside, all are tried again in order (a short hold of the free voice after one
	# timeout must not leave the cue without voice next to a refused key)
	libere = [m for m in lant if not _tinut(m, acum)] or lant
	if mostra:
		libere = [motor] + [m for m in libere if m != motor]
	elif _tinut(motor, acum) and _tinute.get(motor, (0, ""))[1] == "incet" and "google_gratuit" in libere:
		libere = ["google_gratuit"] + [m for m in libere if m != "google_gratuit"]		# late: the fast one, not another paid one
	if dupa in lant and not mostra and (not _tinut(dupa, acum) or _tinute.get(dupa, (0, ""))[1] == "incet"):
		libere = [dupa] + [m for m in libere if m != dupa]
	erori = []
	barbat = eBarbat(motor, voce, ton)
	for m in libere:
		# a man's voice is not followed by a woman's in the middle of a film when it can be helped
		A._fir.ton = ton if m == motor else ("mult" if barbat else tonImplicit(m, voceRezerva(m, voce))) if m == "google_gratuit" else "normal"
		try:
			k = secret if secret else ("" if m in FARA_CHEIE else cu_cheie(m))
			# the chosen service keeps its exact voice (an ElevenLabs voice ID of the user's own included)
			data = pcm(m, voce if m == motor else voceRezerva(m, voce, barbat=barbat), text, speed, k, region)
		except Exception as ex:
			e = _textEroare(ex)
			erori.append((m, e))
			if e == "local":
				break		# this receiver could not decode it in time: no service is set aside
			if not secret:
				_tine(m, e, ceas())
			continue
		if m != motor or not _tinut(m, acum):
			_elibereaza(m)
		A._fir.cine = m
		if motor not in ("paul", "piper"):
			notaPaul(m == "paul")
		semn = (m, tuple(erori))
		if (erori or m != motor) and _jurnal_rezerva[0] != semn:
			_jurnal_rezerva[0] = semn
			_jurnal("voice read with %s (%s)" % (m, ", ".join("%s failed: %s" % x for x in erori) or
				"%s set aside" % motor))
		return data, ""
	if erori and _jurnal_rezerva[0] != tuple(erori):
		_jurnal_rezerva[0] = tuple(erori)
		_jurnal("no voice service could read the cue: %s" % ", ".join("%s: %s" % x for x in erori))
	first = [e for m, e in erori if m == motor]
	return b"", (first[0] if first else (erori[0][1] if erori else "tinut"))


def salveaza(d, noua=""):
	global _versiune, _eroare, _ocr
	from Components.config import configfile
	d = normalizeaza(d)
	s = setari()
	era_pornit = s.activ.value
	for k in CAMPURI:
		c = getattr(s, k)
		c.value = d[k]
		c.save()
	_versiune += 1
	_eroare = ""
	if _instanta:
		_instanta.stop()
		_instanta.goleste()
	serv = d["motor"]
	gata = threading.Event()
	def scrie():
		global _eroare
		try:
			if precedent:
				precedent.wait()
			cheie(serv, noua.strip())
			_cont["schimbat"] = time.monotonic()
		except Exception:
			_eroare = _("Nu am putut salva cheia pentru voce.")
		finally:
			gata.set()
	if noua and serv not in FARA_CHEIE:
		precedent = _scrieri.get(serv)
		_scrieri[serv] = gata
		threading.Thread(target=scrie, daemon=True).start()
	configfile.saveInBackground()
	leaga()
	if d["activ"] and not era_pornit:
		# only when the dubbing is turned on, not at every save (a person who turned speech off keeps it off)
		pornesteVorbirea()
	if _ocr is None:
		from enigma import eTimer
		from Components import HdsOcrSubtitrari
		_ocr = eTimer()
		_ocr.callback.append(HdsOcrSubtitrari.puneLegatura)
	_ocr.start(1, True)


_vorbire = {"timer": None, "incercari": 0}


def pornesteVorbirea():
	"""DUB1912A (Eduard 18.12 19:47): dubbing on = the whole chain on, with no other setting: when a speech key is
	saved and speech subtitles are off (and not limited to chosen channels), they are turned on too, in the menu
	language as set there. Without a speech key the dubbing reads the channel's own subtitles and says so."""
	global _eroare
	from Components import HdsVorbire as V
	s = V.initConfig()
	if s.pornit.value or s.numai_alese.value:
		return
	if not any(V.cheiPuse().values()) and getattr(getattr(s, "recunoastere", None), "value", "internet") == "internet":
		_eroare = _("Fără cheie, dublajul citește numai canalele cu subtitrare.")
		return
	_vorbire["incercari"] = 0
	if _vorbire["timer"] is None:
		from enigma import eTimer
		_vorbire["timer"] = eTimer()
		_vorbire["timer"].callback.append(_pornesteVorbirea)
	_vorbire["timer"].start(300, True)


def _pornesteVorbirea():
	from Components import HdsVorbire as V
	if V.initConfig().pornit.value or not activ():
		return
	# a save already running (ours or another screen's) is waited for, a few times
	if not V.salveaza({"pornit": True}):
		_vorbire["incercari"] += 1
		if _vorbire["incercari"] < 20:
			_vorbire["timer"].start(500, True)
		return
	_jurnal("speech subtitles turned on with the dubbing")


def activ():
	return setari().activ.value


_ascuns_canal = [False]


def ascuns():
	return activ() and (_ascuns_canal[0] or not setari().vizibil.value)


def peCanalAscuns():
	return activ() and _ascuns_canal[0]


def ascundePeCanal(pe):
	"""SPS2112A: the person turned the subtitles off on this channel: its text is read by the voice and not shown"""
	if bool(pe) == _ascuns_canal[0]:
		return
	inainte = ascuns()
	_ascuns_canal[0] = bool(pe)
	if ascuns() == inainte:
		return
	try:
		from enigma import eSubtitleWidget
		if hasattr(eSubtitleWidget, "setSpeechHandler"):
			eSubtitleWidget.setSpeechHandler(pagina if activ() else None, int(ascuns()))
	except ImportError:
		pass


_iesire = {"legat": False, "stereo": False}


def legaIesirea():
	"""PRP2112A (.129, 21.12: with Dolby sent as it is to the TV our voice does not reach it): while the dubbing is on in the
	settings the sound output is stereo (AVSwitch.tineStereo; the setting of the user is not changed). The driver loses the
	sound when its switch is written during playback (a film left silent, 21.12 11:24), so it is written only between two
	services: at the end of the old one, or now when nothing plays."""
	if not _iesire["legat"]:
		if not activ():
			return
		from Components.HdsFraze import legaCanalul
		_iesire["legat"] = legaCanalul(_laCanalIesire)
	try:
		import NavigationInstance
		if NavigationInstance.instance.getCurrentlyPlayingServiceReference() is None:
			aplicaIesirea()
	except Exception as e:
		_jurnal("sound output: %s" % e.__class__.__name__)


def _laCanalIesire(ev):
	from Components.HdsFraze import felEveniment
	if felEveniment(ev) == "sfarsit":
		aplicaIesirea()


def aplicaIesirea():
	dorit = bool(activ())
	if dorit == _iesire["stereo"]:
		return
	_iesire["stereo"] = dorit
	try:
		from Components import AVSwitch
		if AVSwitch.tineStereo(dorit):
			_jurnal("sound output on stereo: the dubbing is on" if dorit else "sound output back to the user's setting")
	except Exception as e:
		_jurnal("sound output: %s" % e.__class__.__name__)


def cerePaul():
	"""dubbing in Romanian is on: the voice without internet is brought now, while there is internet"""
	from Components import HdsDublajPaul
	try:
		if _limba() == "ro" and not P.pc():
			HdsDublajPaul.cerePachetul()
	except Exception as e:
		_jurnal("Paul: %s" % e.__class__.__name__)


def leaga():
	from enigma import eSubtitleWidget
	legaIesirea()
	P.server(setari().server.value)
	if activ():
		cerePaul()
	if hasattr(eSubtitleWidget, "setSpeechHandler"):
		eSubtitleWidget.setSpeechHandler(pagina if activ() else None, int(ascuns()))
	if activ():
		try:
			from Components import HdsFilmAvans
			HdsFilmAvans.interior()		# turned on in the middle of a film with its subtitle inside
		except Exception as e:
			_jurnal("inner subtitle: %s" % e.__class__.__name__)


def replica(text, d):
	voice, m = d["voce"], d["motor"]
	if m == "elevenlabs" and d["identificator"].strip():
		voice = d["identificator"].strip()
	text = re.sub(r"<[^>]*>|\{\\[^}]*\}", "", text)
	match = re.match(r"^\s*[-–]?\s*[\[(]?(femeie|ea|woman|female|bărbat|barbat|el|man|male)(?:[\])]|:)\s*", text, re.I)
	if match and d["personaje"]:
		if m in ("edge", "azure", "gemini", "openai", "elevenlabs") and voice in A.VOCI[m]:
			i = A.VOCI[m].index(voice)
			male = match.group(1).lower() in ("bărbat", "barbat", "el", "man", "male")
			voice = A.VOCI[m][i - i % 2 + int(male)]
		text = text[match.end():]
	return voice, curataVoce(text)[:800]


class Redare(threading.Event):
	# Rezultatul aparține exclusiv acestei redări, inclusiv după anulare.
	proces = None
	rezultat = None


# DUB1912A (Eduard 18.12 20:08): a new film cue no longer cuts the one being read. It waits in this queue and starts
# right after (its voice is made while the current one plays); when cues pile up the voice speeds up instead of
# skipping (COADA_MAX only bounds memory when the film is far ahead).
COADA_MAX = 6
GRABA_MAX = 1.8		# at most this much faster than the chosen speed (and never over 200%)
TERMEN_SINTEZA_S = 8.0	# a film cue whose voice is still being made is waited for this long after its turn came
_spus_stare = {}		# status text -> when "not read" was last logged (once a minute)


def graba(asteapta, viteza):
	"""playback factor for a cue that starts with `asteapta` other cues still waiting behind it"""
	if asteapta <= 0:
		return 1.0
	return max(1.0, min(GRABA_MAX, 1.0 + 0.2 * asteapta, 200.0 / max(50, viteza)))


def _jurnal(text):
	print("[HdsDublaj] %s" % text)


def _cuvant(c):
	return re.sub(r"\W+", "", c, flags=re.UNICODE).casefold()


def parteNoua(vechi, nou):
	"""DUB1912A (SE .102, Al Jazeera, 19.12): live subtitles roll: each page repeats the end of the previous one word for
	word ("... linia doi" -> "linia doi linia trei"). Only the words after an exact overlap of at least 3 words are read,
	and a page whose words (3 or more) all stand in a row inside the previous one is not read again. Ordinary dialogue
	("Te iubesc." -> "Te iubesc și eu.", "Eu nu știu." -> "Nu știu.") is read whole."""
	if not vechi or not nou:
		return nou
	v = [_cuvant(c) for c in vechi.split()]
	cuvinte = nou.split()
	n = [_cuvant(c) for c in cuvinte]
	if len(n) >= 3 and _inauntru(n, v):
		return ""
	for k in range(min(len(v), len(n)), 2, -1):
		if v[-k:] == n[:k]:
			return " ".join(cuvinte[k:])
	return nou


def _inauntru(a, b):
	"""the word list a stands, in a row, inside the word list b"""
	return any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1))


def cuprins(vechi, nou):
	"""True when a waiting cue (3 words or more) stands word for word inside the new cue (a rolling page that grew):
	the new one replaces it in the queue, its words are not lost"""
	v = [_cuvant(c) for c in vechi.split()]
	return len(v) >= 3 and _inauntru(v, [_cuvant(c) for c in nou.split()])


class Motor:
	"""The workers make PCM. Only the UI clock may change the film volume."""
	procent_acum = procent_tinta = 100.0		# the channel under the voice (100 = untouched)
	revine_la = aude_pana = 0.0
	cine, pana_cand = {}, {}		# voice asked -> the service that made it; -> when it is needed (pregateste)
	legate, ultima = {}, (None, 0.0)	# a cue in the middle of a sentence -> the one before it; the last film cue asked
	epoca = 0			# PRP2112A: +1 at every change of channel; a voice asked before it is never played
	blocat_pana = 0.0
	def __init__(self):
		from enigma import eTimer, eDVBVolumecontrol
		self.vol = eDVBVolumecontrol.getInstance()
		self.timer = eTimer()
		self.timer.callback.append(self.pas)
		self.cond = threading.Condition()
		self.cache = OrderedDict()
		self.coada = OrderedDict()
		self.lucru = set()
		self.canal = self.cerere = None
		self.generatie = 0
		self.stare = ""
		self.redare = None
		self.atenuat = False
		self.urmeaza = deque()		# waiting film cues: (key, film volume %, engine, entry time, speed %, voice volume %)
		self.volum_voce = 100
		self.ultimul_text = ""		# last film cue as it came (to read only the new words of rolling subtitles)
		self.intrat = 0.0
		self.factor = 1.0
		self.cine, self.pana_cand, self.legate = {}, {}, {}
		self.masurari = deque(maxlen=64)	# (wait from entry to voice in s, queue left, factor, result) per cue
		self.rampa = eTimer()
		self.rampa.callback.append(self.pasRampa)
		from Components.HdsFraze import legaCanalul
		legaCanalul(self.laEveniment, self.laStandby)
		for i in range(2):
			threading.Thread(target=self.fir, name="HdsDublaj%d" % i, daemon=True).start()

	def laEveniment(self, ev):
		"""PRP2112A (Eduard 21.12 11:08: "when the channel is changed it goes on reading the subtitles of the channel
		before"): the end or the start of the main service cancels everything of the old one. A page that only leaves the
		screen does not (pagina, mod -1), nor does a change in the small picture (it has no events here)."""
		from Components.HdsFraze import felEveniment
		fel = felEveniment(ev)
		if fel:
			self.anuleaza("channel changed")
			# the widget of the old channel may still show a page before it is taken down
			self.blocat_pana = time.monotonic() + BLOCAT_S if fel == "sfarsit" else 0.0

	def laStandby(self, element=None):
		self.anuleaza("standby")

	def anuleaza(self, motiv):
		"""the cue being read, those waiting, the voices asked for and those being made: nothing of them is heard any more
		(the samples and the screen reader go on)"""
		self.epoca += 1
		with self.cond:
			cerute = [k for k in self.coada if not k[6]]
			for k in cerute:
				del self.coada[k]
			in_lucru = len(self.lucru)
		self.ultimul_text, self.ultima = "", (None, 0.0)
		asteptau, citea = len(self.urmeaza), self.canal == "film" and self.cerere is not None
		self.urmeaza.clear()
		if citea:
			self.masurari.append((time.monotonic() - self.intrat, asteptau, self.factor, "taiat"))
			self._opresteCurent()
		if citea or asteptau or cerute:
			_jurnal("%s: %s, %d waiting and %d voices asked for dropped, %d being made" % (motiv, "cue cut" if citea else
				"no cue was read", asteptau, len(cerute), in_lucru))

	def goleste(self):
		with self.cond:
			self.cache.clear()
			self.coada.clear()

	def fir(self):
		while True:
			with self.cond:
				while not self.coada:
					self.cond.wait()
				k, secret = self.coada.popitem(last=False)
				self.lucru.add(k)
				epoca = self.epoca
			m, v, text, speed, region, version, sample, ton = k
			pending = _scrieri.get(m)
			if pending and not secret:
				pending.wait(5)
			pana = self.pana_cand.get(k)
			dupa = self.cine.get(self.legate.pop(k, None), ("",))[0]
			A._fir.cine, A._fir.serviciu_s = "", 0.0
			# a sample is the chosen voice, however late it comes
			A._fir.rabdare = 60 if sample else None if pana is None else pana - time.monotonic()
			data, error = sintezaCuRezerve(m, v, text, speed, region, secret, ton=ton, mostra=bool(sample), dupa=dupa)
			cine = (A._fir.cine, A._fir.serviciu_s)
			with self.cond:
				self.lucru.discard(k)
				if version == _versiune and (epoca == self.epoca or sample):
					self.cache[k] = (time.monotonic(), data, error)
					self.cine[k] = cine
					for x in [x for x in self.cine if x not in self.cache and x != k]:
						del self.cine[x]
					while len(self.cache) > 10 or sum(len(x[1]) for x in self.cache.values()) > 5500000:
						self.cache.popitem(last=False)

	def _leaga(self, k, now):
		"""a cue that goes on with the sentence of the one before it is read by the same voice"""
		with self.cond:
			if k in self.cache or k in self.lucru or k in self.coada:
				return
			vechi, de_la = self.ultima
			continua = vechi is not None and now - de_la < LEGAT_S and not vechi[2].rstrip(" \"'”»)]").endswith((".", "!", "?", "…"))
			if continua:
				if len(self.legate) > 40:
					self.legate.clear()
				self.legate[k] = vechi
			self.ultima = (k, de_la if continua else now)

	def _pregateste(self, k, secret="", primul=False):
		"""ask the workers for the voice of k (first in line for the cue that must play now)"""
		now = time.monotonic()
		with self.cond:
			if k in self.cache:
				t, b, _error = self.cache[k]
				if secret or now - t > (90 if b else 2):
					del self.cache[k]
			if k not in self.cache and k not in self.lucru:
				self.coada[k] = secret
				if primul:
					self.coada.move_to_end(k, last=False)
			# DUB1912A (SE .102, dense subtitles): the cue playing next and the queued ones are made before the
			# warm-ups of later pages, and only warm-ups are dropped when the list is long
			nevoie = [self.cerere] + [x[0] for x in self.urmeaza]
			for x in reversed(nevoie):
				if x in self.coada:
					self.coada.move_to_end(x, last=False)
			for x in reversed(list(self.coada)):
				if len(self.coada) <= 4:
					break
				if x not in nevoie:
					del self.coada[x]
			self.cond.notify()

	def _incepe(self, canal, k, procent, motor_ales, intrat, factor=1.0, volum_voce=100):
		self.canal, self.cerere = canal, k
		self.termen = time.monotonic() + (4 if canal == "film" else 16)
		self.procent = procent
		self.ultimul_motor = motor_ales
		self.intrat = intrat
		self.factor = factor
		self.volum_voce = volum_voce
		self.pornit = intrat
		self.randul = time.monotonic()		# when this cue's turn came
		self.stare = _("Pregătesc vocea…")

	# ------------------------------------------------------------ the channel under the voice, stereo while it reads
	def atenueaza(self, procent):
		"""PRP2112A: the channel goes down slowly (RAMPA_S) while the voice reads; at 100% it is never touched"""
		if procent >= 100 or not hasattr(self.vol, "setMoviePercent"):
			return
		self.procent_tinta, self.revine_la = float(procent), 0.0
		self.rampa.start(RAMPA_PAS_MS, False)

	def revino(self):
		"""back to the full channel, after a short pause: between two cues it does not go up and down"""
		if self.procent_tinta < 100:
			self.procent_tinta = 100.0
			self.revine_la = time.monotonic() + REVENIRE_S
			self.rampa.start(RAMPA_PAS_MS, False)

	def pasRampa(self):
		if self.revine_la and time.monotonic() < self.revine_la:
			return
		pas = 100.0 * RAMPA_PAS_MS / 1000.0 / RAMPA_S
		dif = self.procent_tinta - self.procent_acum
		self.procent_acum = self.procent_tinta if abs(dif) <= pas else self.procent_acum + (pas if dif > 0 else -pas)
		self.vol.setMoviePercent(int(round(self.procent_acum)))
		if self.procent_acum == self.procent_tinta:
			self.rampa.stop()

	def cere(self, text, canal, d, anticipat=False, secret="", factor=None):
		"""factor given: a whole sentence of HdsFraze (it plays now, or right after the current one; no words are taken off
		its start, the pages do not repeat there)"""
		voice, text = replica(text, d) if canal == "film" else (d["voce"], text.strip()[:800])
		if d["motor"] == "elevenlabs" and d["identificator"].strip():
			voice = d["identificator"].strip()
		if not text or self.vol.isMuted() or not self.vol.getVolume():
			if canal == "mostra":
				self.stare = _("Pornește sunetul pentru a asculta mostra.")
			return
		now = time.monotonic()
		venit = text
		if canal == "film" and not anticipat and factor is None:
			text = parteNoua(self.ultimul_text, text)
			if not text:
				self.ultimul_text = venit
				return
		k = (d["motor"], voice, text, d["viteza"], d["regiune"], _versiune, now if secret or canal == "mostra" else 0, d.get("ton", "normal"))
		if canal == "film":
			self._leaga(k, now)
		A.VOLUM[0] = d.get("volum_voce", 100)		# made louder while it is decoded, not when its turn comes
		if not anticipat:
			if canal == "film" and (self.canal in ("cititor", "mostra") or self.cerere == k):
				return
			if canal == "film" and self.canal == "film" and self.cerere is not None:
				# a cue is being read: this one waits its turn, its voice is made meanwhile; waiting cues that the new
				# one holds almost entirely (a rolling page that grew) are replaced by it, their words are not lost
				inlocuite = [x for x in self.urmeaza if cuprins(x[0][2], text)] if factor is None else ()
				if inlocuite:
					self.urmeaza = deque(x for x in self.urmeaza if x not in inlocuite)
				self.ultimul_text = venit
				if all(x[0] != k for x in self.urmeaza):
					self.urmeaza.append((k, d["volum"], d["motor"], now, d["viteza"], d.get("volum_voce", 100)))
					while len(self.urmeaza) > COADA_MAX:
						vechi = self.urmeaza.popleft()
						_jurnal("cue dropped: %d cues waiting, the film is far ahead" % COADA_MAX)
						self.masurari.append((now - vechi[3], len(self.urmeaza), 1.0, "aruncat"))
				self._pregateste(k)
				return
			self.stop()
			self._incepe(canal, k, d["volum"], d["motor"], now, factor=factor or 1.0, volum_voce=d.get("volum_voce", 100))
			if canal == "film":
				self.ultimul_text = venit
		self._pregateste(k, secret, primul=not anticipat)
		if not anticipat:
			self.pas()

	def _opresteCurent(self, pastreaza_atenuarea=False):
		"""end the cue being played or prepared (the queue stays)"""
		if self.cerere:
			with self.cond:
				self.coada.pop(self.cerere, None)
		self.generatie += 1
		self.timer.stop()
		proces = self.redare.proces if self.redare else None
		self.canal = self.cerere = self.redare = None
		self.stare = ""
		if proces:
			opresteAplay(proces, asteapta=False)
		if self.atenuat:
			self.aude_pana = time.monotonic() + 0.5
		if not pastreaza_atenuarea:
			self.revino()
			self.atenuat = False

	def stop(self, canal=None):
		if canal and canal != self.canal and not (canal == "film" and self.urmeaza):
			return
		self.ultimul_text = ""
		if self.redare and self.redare.proces and self.redare.rezultat is None and self.canal == "film":
			_jurnal("cue cut: stopped (jump, end of film, settings or another voice); %d waiting dropped" % len(self.urmeaza))
			self.masurari.append((time.monotonic() - self.intrat, len(self.urmeaza), self.factor, "taiat"))
		self.urmeaza.clear()
		self._opresteCurent()

	def _urmatoarea(self):
		"""start the next waiting film cue, if any; True when one started"""
		if not self.urmeaza:
			return False
		k, procent, motor_ales, intrat, viteza, volum_voce = self.urmeaza.popleft()
		self._incepe("film", k, procent, motor_ales, intrat, graba(len(self.urmeaza), viteza), volum_voce)
		self._pregateste(k, primul=True)
		return True

	def reda(self, gen, pcm, start, factor=1.0, volum=100):
		proc = None
		try:
			if factor > 1.0 or volum != 100:
				try:
					pcm = A.grabeste(pcm, factor, volum)
				except Exception:
					pass
			proc = subprocess.Popen(["aplay", "-q", "-t", "raw", "-f", "S16_LE", "-c", "1", "-r", "48000"],
				stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
			if gen == self.generatie:
				start.proces = proc
				if not start.wait(2):
					start.rezultat = "eroare"
			if gen != self.generatie or not start.is_set():
				return
			proc.communicate(input=pcm, timeout=22)
			if proc.returncode:
				raise IOError("alsa")
			if gen == self.generatie:
				start.rezultat = "gata"
		except Exception:
			if gen == self.generatie:
				start.rezultat = "eroare"
		finally:
			if proc and proc.poll() is None:
				opresteAplay(proc)

	def _sfarsit(self, stare=""):
		"""the current cue is over (played, failed or no voice in time): the next one starts at once"""
		urmeaza = bool(self.urmeaza)
		self._opresteCurent(pastreaza_atenuarea=urmeaza)
		self.stare = stare
		if self._urmatoarea():
			self.pas()

	@staticmethod
	def spunePaul():
		"""one message in a session: the internet voice does not answer, the voice of the receiver reads"""
		_spus_paul[0] = False
		from Screens.MessageBox import MessageBox
		from Tools import Notifications
		Notifications.AddPopup(_("Vocea de pe internet nu răspunde: subtitrările sunt citite acum de Paul, vocea de pe receptor."), MessageBox.TYPE_INFO, 8, "HdsDublajPaul")

	def pas(self):
		if _spus_paul[0]:
			self.spunePaul()
		if not self.cerere or self.vol.isMuted() or not self.vol.getVolume():
			self.stop()
			return
		if self.redare and (self.redare.rezultat or time.monotonic() > self.termen):
			error = self.redare.rezultat != "gata"
			if self.canal == "film":
				self.masurari.append((self.pornit - self.intrat, len(self.urmeaza), self.factor,
					"gata" if not error else "eroare"))
			self._sfarsit(_("Nu am putut reda vocea. Verifică ieșirea audio.") if error else "")
			return
		if self.redare is None:
			with self.cond:
				entry = self.cache.get(self.cerere)
				lucreaza = self.cerere in self.lucru
			acum = time.monotonic()
			if acum > self.termen and entry is None and lucreaza and self.canal == "film" and acum < self.randul + TERMEN_SINTEZA_S:
				# DUB1912A (SE .102, 19.12: 3 of ~40 cues skipped as "no voice in time"): the voice is still being made
				# (a slow answer from the voice service); a cue is not given up while its synthesis still runs
				self.termen = acum + 0.5
			if time.monotonic() > self.termen or (entry and not entry[1]):
				if entry is None:
					stare = _("Vocea nu a răspuns la timp.")
				elif entry[2] == "401" and self.ultimul_motor == "azure":
					stare = textCheieAzure()
				elif entry[2] in ("key", "401", "403"):
					stare = _("Verifică cheia serviciului de voce.")
				elif entry[2] == "429":
					stare = _("Serviciul de voce a atins limita de cereri.")
				elif self.ultimul_motor == "casa":
					stare = _("Verifică serverul și vocea instalată pe calculator.")
				elif self.ultimul_motor == "piper":
					stare = _("Verifică dacă vocea Piper este instalată.")
				else:
					stare = _("Nu am putut genera vocea. Verifică serviciul ales.")
				if entry is not None:
					# TRS1912A: every voice service failed; the message names the chosen one and what it said
					stare = "%s: %s" % (nume().get(self.ultimul_motor, self.ultimul_motor), stare)
				if self.canal == "film":
					_jurnal("cue without voice (%s)" % (entry[2] if entry else "no voice in time"))
					self.masurari.append((time.monotonic() - self.intrat, len(self.urmeaza), self.factor, "fara voce"))
				self._sfarsit(stare)
				return
			if entry:
				if self.canal == "film":
					asteptata(self.cerere, entry[0], self.randul)
				self.termen = time.monotonic() + 24
				self.redare = Redare()
				threading.Thread(target=self.reda, args=(self.generatie, entry[1], self.redare,
					self.factor if self.canal == "film" else 1.0), daemon=True).start()
		if self.redare and self.redare.proces and not self.redare.is_set():
			if not self.atenuat:
				self.atenueaza(self.procent)
			self.atenuat = True
			self.stare = _("Se aude vocea.")
			self.pornit = time.monotonic()
			if self.canal == "film":
				_jurnal("cue start: %.2f s after the subtitle, %d waiting, speed x%.2f: %s" % (self.pornit - self.intrat,
					len(self.urmeaza), self.factor, self.cerere[2][:48]))
			self.redare.set()
		self.timer.start(15, True)


LEGAT_S = 20.0		# subtitles without punctuation are not one endless sentence
BLOCAT_S = 0.4		# after the end of a service its last pages are not read, until the next one starts
RAMPA_S = 0.5		# the channel goes from 100% to 0% in this time (and back)
RAMPA_PAS_MS = 40
REVENIRE_S = 0.8	# the channel comes back only after this long without voice


# PRP2112A: whole sentences (Components/HdsFraze.py) show each cue together with its voice, so they ask here first
def asteptata(k, gata, rand):
	"""the voice of k came at `gata`, its turn was at `rand`: counted against the chosen service only as long as the
	service itself took (the decoding is the same for all of them)"""
	cine, serviciu_s = _instanta.cine.get(k, ("", 0.0)) if _instanta else ("", 0.0)
	if cine == k[0]:
		noteazaIntarzierea(k[0], min(gata - rand, serviciu_s))


def pregateste(text, peste=None):
	"""the voice of a sentence is made now, to be there when its turn comes; peste: in how many seconds that is, when known
	(a slow voice is then waited for, instead of a faster one)"""
	k = _cheia(text)
	if k is None:
		return
	m = motor()
	if peste is not None:
		if len(m.pana_cand) > 40:
			m.pana_cand.clear()
		m.pana_cand[k] = time.monotonic() + peste
	m.cere("\n".join(deCitit([text])), "film", valoriVoce(din_timp), True)


# AVA2112A: the lines of a film known ahead are read from Components/HdsFilmAvans.py, each at its own moment, with voices made
# before; the pages of the subtitle widget are then not read a second time. avans[0]() is True while it does.
avans = [None]


def redaGata(pcm, text=""):
	"""a voice made ahead (48 kHz mono, trimmed, at its speed and loudness) starts now; False when the sound is off or
	something is still read"""
	m = motor()
	if m.canal is not None or m.urmeaza or m.vol.isMuted() or not m.vol.getVolume():
		return False
	d = valori()
	k = ("avans", "", text, 100, "", _versiune, 0)
	with m.cond:
		m.cache[k] = (time.monotonic(), pcm, "")
	m._incepe("film", k, d["volum"], d["motor"], time.monotonic())
	m.pas()
	with m.cond:
		m.cache.pop(k, None)
	return True


def _cheia(text):
	d = valoriVoce(din_timp)
	text = deCitit([text])
	if not text:
		return None
	voice, text = replica("\n".join(text), d)
	return (d["motor"], voice, text, d["viteza"], d["regiune"], _versiune, 0, d.get("ton", "normal")) if text else None


def vocea(text, de_la=None):
	"""seconds of voice ready for this sentence; 0.0: none will come (not read, sound off, failed); None: being made.
	de_la: when the sentence could have been shown, for the services that make it wait"""
	k = _cheia(text)
	if k is None or _instanta is None or _instanta.vol.isMuted() or not _instanta.vol.getVolume():
		return 0.0
	with _instanta.cond:
		entry = _instanta.cache.get(k)
	if entry is None:
		return None
	if de_la is not None:
		asteptata(k, entry[0], de_la)
	return len(entry[1]) / 96000.0


def ocupat():
	"""a film cue is being read or waits"""
	return bool(_instanta and (_instanta.canal is not None or _instanta.urmeaza))


def propozitie(text, factor=1.0):
	text = deCitit([text])
	if text:
		motor().cere("\n".join(text), "film", valoriVoce(din_timp), factor=max(1.0, factor))


def seAude():
	"""our voice is in the sound of the receiver now (HdsVorbireSunet: the PCM copy carries it)"""
	return bool(_instanta and (_instanta.atenuat or time.monotonic() < _instanta.aude_pana))


def motor():
	global _instanta
	if not _instanta:
		if not _iesire["legat"]:
			legaIesirea()
		_instanta = Motor()
	return _instanta


# DUB1912A (Eduard 18.12 20:04): status and error texts that our code puts on the subtitle line ("Gemini answered
# unexpectedly (HTTP 503). Retrying...") are never read aloud: whoever puts such a text there registers it here.
_stari = OrderedDict()


def nuCiti(*texte):
	"""texts shown on the subtitle line that are not cues: the dubbing never reads them"""
	for t in texte:
		t = " ".join((t or "").split())
		if t:
			_stari[t] = True
			_stari.move_to_end(t)
	while len(_stari) > 64:
		_stari.popitem(last=False)


_DESCRIERI = re.compile(r"\[[^\]\n]{1,90}\]")
_ORNAMENTE = "%\u20ac$\u00a3&+=@\u00b0"		# read with their meaning
_GHILIMELE = "\"\u201e\u201c\u201d\u201f\u00ab\u00bb\u2039\u203a"


def curataVoce(text):
	"""PRP2112A (Eduard 21.12 11:00, song lines "*Drumul pare mult prea lung" read as "asterisk ..."): what the voice gets.
	The words are all kept, also those between two asterisks (sung lines); the signs that are no letter, figure or usual
	punctuation go, quotes and dashes between words become a short pause, repeated signs become one. Not read at all:
	the descriptions in square brackets. The screen keeps everything."""
	text = _DESCRIERI.sub(" ", text)
	iesire = []
	n = len(text)
	for i, c in enumerate(text):
		inainte = text[i - 1] if i else " "
		dupa = text[i + 1] if i + 1 < n else " "
		if c.isalnum() or c.isspace() or c in ".,;?!" or c in _ORNAMENTE or unicodedata.category(c)[0] == "M":
			iesire.append(c)
		elif c == ":":
			iesire.append(c)
		elif c in "'\u2019\u02bc":
			iesire.append(c if inainte.isalnum() and dupa.isalnum() else " ")
		elif c in "-\u2010\u2011" and inainte.isalnum() and dupa.isalnum():
			iesire.append("-")
		elif c == "/" and inainte.isdigit() and dupa.isdigit():
			iesire.append(c)
		elif c == "\u2026":
			iesire.append(".")
		elif c in _GHILIMELE or c in "-\u2010\u2011\u2013\u2014":
			iesire.append(" , ")
		else:
			iesire.append(" ")
	text = " ".join("".join(iesire).split())
	text = re.sub(r"([.,;:?!])(?:\s*\1)+", r"\1", text)		# "...", "!!!", ", ,"
	text = re.sub(r"\s+([.,;:?!])", r"\1", text)
	text = re.sub(r",+([.;:?!])", r"\1", text)
	text = re.sub(r"([.;:?!]),+", r"\1", text)
	text = re.sub(r"([?!])[.?!]+", r"\1", text)
	text = text.lstrip(" .,;:?!")
	return text if any(c.isalnum() for c in text) else ""


def deCitit(linii):
	"""PRP2112A (Eduard 21.12 10:24, .129): the lines of a page that are read: none of a page left untranslated (its mark,
	"(netradus) ..."), none without a word in it (curataVoce)"""
	try:
		from Components.HdsTraducereSubtitrari import textNetradus
		semn = textNetradus()
	except Exception:
		semn = ""
	if semn and any(l.lstrip().startswith(semn) for l in linii if l):
		return []
	return [l for l in linii if l and curataVoce(l)]


def replici(linii):
	"""only the cue lines of a page: no registered status text, no empty line"""
	return [l for l in linii if l and l.strip() and " ".join(l.split()) not in _stari]


def pagina(linii, mod=0):
	if avans[0] is not None and avans[0]():
		return
	if mod < 0:
		# DUB1912A: the subtitle widget sends -1 when its page leaves the screen (also at the normal end of a page
		# without translation): the waiting cues go, the cue being read is finished, never cut. After a jump or a zap
		# that cue still ends (a few seconds); zap and stop of speech subtitles stop it at once (HdsVorbireTV.sterge).
		if _instanta:
			if _instanta.urmeaza:
				_jurnal("cues dropped: the page left the screen, %d waiting" % len(_instanta.urmeaza))
			_instanta.urmeaza.clear()
			_instanta.ultimul_text = ""
		return
	if _instanta and time.monotonic() < _instanta.blocat_pana:
		return		# the last page of the channel that has just ended
	toate = [l for l in (linii or []) if l and l.strip()]
	linii = replici(toate)
	if len(linii) < len(toate) and activ():
		t = " ".join(toate[0].split())[:60]
		if time.monotonic() - _spus_stare.get(t, -60) >= 60:
			_spus_stare[t] = time.monotonic()
			_jurnal("status text on the subtitle line not read: %s" % t)
	if activ() and linii:
		from Components.HdsStandbyTv import tvStins
		if not tvStins():
			if mod == 2:
				from Components import HdsTraducereSubtitrari as T
				if T.initConfig().pornit.value:
					translated = T.instanta().laPagina(0, linii, 1, 0)
					if not isinstance(translated, list):
						return
					linii = translated
			linii = deCitit(linii)
			if linii:
				motor().cere("\n".join(linii), "film", valoriVoce(imagineIntarziata()), bool(mod))


def spune(text, canal="cititor", viteza=100):
	d = dict(valoriVoce())
	d["viteza"] = max(50, min(200, int(viteza)))
	motor().cere(text, canal, d)


def opreste(canal="cititor"):
	if _instanta:
		_instanta.stop(canal)


def mostra(d=None, secret=""):
	motor().cere(_("Bună ziua! Aceasta este vocea aleasă pentru citire."), "mostra", alegeVocea(normalizeaza(d or valori()), True), secret=secret)


def stare():
	if any(not complete.is_set() for complete in _scrieri.values()):
		return _("Salvez cheia pentru voce…")
	return _eroare or " ".join(x for x in ((_instanta.stare if _instanta else ""), cheieRefuzata()) if x) or P._status


def cheieRefuzata():
	"""the key of the chosen service was refused and another service reads: the user must know it"""
	m = setari().motor.value
	t = _tinute.get(m)
	if m in FARA_CHEIE or not t or t[2] != _versiune or t[1] not in ("401", "403"):
		return ""
	return textCheieAzure() if m == "azure" and t[1] == "401" else "%s: %s" % (nume()[m], _("Verifică cheia serviciului de voce."))
