# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# video_web.py: "Video" in the web interface (HdsWebControl), pair of the Settings > Video screen (Screens/VideoSetup.py).
#
# Same rows as on the TV: "Resolution" and "Frequency" (with "Auto by channel" where the receiver has frequency
# files), color space, color depth and HDR when the driver has them, "On channel change" (zapmode) when
# the driver has the file. SINGLE LOGIC: lists, splitting the mode into the two rows and trying a new
# mode are in Components/VideoOutput.py (screenModes, resolutionChoices, rateRow, splitMode, joinMode,
# tryVideo, keepVideo, cancelVideo); the prompt and messages come from Screens/VideoSetup.py.
#
# A new video mode is tried, not saved directly: on the TV, the same prompt opens as in Settings > Video (CONFIRM_SECONDS,
# default No), and the page shows how many seconds are left and the "Keep" and "Revert" buttons. The first response,
# from the TV or the page, closes the prompt (the page closes it via dlg.close, so the same path); without a response,
# it reverts to the previous mode. The phone remains the place from which a mode that leaves the TV black is reverted.
# A backup timer (a few seconds after the deadline) reverts the mode even if the prompt on the TV hasn't closed
# itself. "On channel change" cannot leave the TV black: it is written and saved directly. Same for "Image 4:3"
# (VideoOutput.policyElement, driver policy file), only when the driver has it. Same for "Channel snapshot on change"
# (Components/HdsUltimaImagine.py, config.av.hds_zap_poza, poza_canal=1|0), only when the receiver has grab. Same for
# "Fast first image" (Components/HdsPrimaImagine.py, config.av.hds_prima_imagine, prima_imagine=1|0), only on HiSilicon
# receivers with libreader. Same for
# the row Movies wider than 16:9 (VideoOutput.policy169Element, config.av.policy_169, driver policy2 file,
# imagine169=letterbox|panscan|scale), only when the driver has policy2 with its list. "HDMI
# colors" (VideoOutput.HdmiColors): YCbCr is written instantly and goes through the same prompt (alone or together
# with a new mode); without "Yes" it is not saved, but the output remains YCbCr until the next boot (the driver has
# no way back). RGB is saved directly and applied at the next boot. In both cases, when the output is YCbCr now,
# the message asks if the receiver should reboot now, and the page shows the reboot button (POST
# /api/video-restart, same path as "Yes" on the TV: TryQuitMainloop 2). GET /api/video is read-only: YCbCr writes are
# done by HdmiColors observers, on their own timer.
# Nothing changes while Settings > Video or the startup assistant is open on the TV (it would break the open screen),
# while a channel search or a trial is running, in standby, and before the web interface has the enigma2 session.
#
# Routes (common gate of HdsJsonResource: local network, then ?token= or the associated
# browser cookie; anything that changes something requires,
#   with cookie, POST, same origin and panel CSRF header): GET /api/video rows, values,
#   choices, current trial POST /api/video-set?resolution=..&frequency=..&colorspace=..&colordepth=..&hdrtype=..&zapmode=..&imagine43=..&imagine169=..&culori_hdmi=..&poza_canal=1|0&prima_imagine=1|0
#                                                          any of them; a new video mode or
#                                                          YCbCr
#   start the trial POST /api/video-confirm keep the tried setting (like
#   "Yes" on the TV) POST /api/video-return previous setting, now (like
#   "No" on the TV) POST /api/video-restart reboot the receiver (after
#   unsaved colors or RGB) GET /video page
#
# THREAD: render_GET / render_POST runs on the enigma2 thread; writes are a few files from /proc/stb/video and
# the channel reboot, like in Settings > Video. The file imports nothing from enigma2 on load: PC tests provide
# their modules (V = Components.VideoOutput, S = Screens.VideoSetup), session, settings file and timer.

import time

# what can be sent and the maximum length
ARGUMENTE = ("rezolutie", "frecventa", "colorspace", "colordepth", "hdrtype", "zapmode", "imagine43", "imagine169",
	"culori_hdmi", "poza_canal", "prima_imagine", "auto_resolution", "deinterlace", "hdmi_bandwidth", "hdmi_4k_stabil", "game_mode")
CULORI = (("colorspace", "HDMI color space"), ("colordepth", "Color depth"), ("hdrtype", "HDR type"))
MAX_VALOARE = 40
# fallback timer: seconds after the prompt deadline, the mode reverts even if the prompt did not close itself
REZERVA_S = 5
# receiver reboot starts after these seconds, so the response reaches the phone first
REPORNIRE_S = 1
# how long the page shows the result of the last trial
ULTIMUL_S = 60
ECRANE_OCUPATE = ("VideoSetup", "HdsStartWizard")

# ongoing trial (only one): id, prompt window, what the driver had before, deadline, fallback timer; video
# = new mode in trial, colors = "HDMI colors" changed, culori_scrise = YCbCr written for trial, culori_text
# = what is said after "Yes" (RGB chosen with a mode)
_INCERCARE = {"id": 0, "activa": False, "dlg": None, "inainte": None, "pana_la": 0, "ceas": None, "fisier": None,
	"video": True, "culori": False, "culori_scrise": False, "culori_text": None}
_ULTIMUL = {"mesaj": "", "reusit": None, "t": 0, "repornire": False}


def _t(text):
	"""Translation of enigma2 (_ function from builtins), or the text itself if it does not exist (on PC)."""
	if not text:
		return text or ""
	try:
		return _(text)  # noqa: F821
	except NameError:
		return text


def _continutElements():
	try:
		from Components import HdsVideoContinut
		return HdsVideoContinut.elements()
	except ImportError:
		return []


def _hdmiStare():
	try:
		from Components import HdsHdmiBanda
		return HdsHdmiBanda.state()
	except ImportError:
		return {"status":"unknown"}


def _continutStare():
	from Components import HdsHdmi4kStabil
	from Components import HdsModJoc
	from Components import HdsVideoContinut
	return [{"cheie":key, "eticheta":_t(label), "valoare":"1" if el.value else "0",
		"descriere": _t(HdsHdmi4kStabil.DESCRIPTION) if key == HdsHdmi4kStabil.KEY else _t(HdsModJoc.DESCRIPTION) if key == HdsModJoc.KEY else _t(HdsVideoContinut.DESCRIPTION) if key in ("auto_resolution", "deinterlace") else "",
		"alegeri":[["0",_t("No")],["1",_t("Yes")]]} for key,label,el in _continutElements()]


def _v(V=None):
	if V is not None:
		return V
	from Components import VideoOutput
	return VideoOutput


def _s(S=None):
	if S is not None:
		return S
	from Screens import VideoSetup
	return VideoSetup


def _fisierSetari(configfile=None):
	if configfile is not None:
		return configfile
	from Components.config import configfile as fisier
	return fisier


def _ceasImplicit(secunde, functie):
	"""a eTimer once; returned to be kept alive while running"""
	from enigma import eTimer
	ceas = eTimer()
	ceas.callback.append(functie)
	ceas.start(int(secunde * 1000), True)
	return ceas


def _jurnal(text):
	print("[HdsWebControl] video: %s" % text)


def _alegeri(element):
	"""[[value, translated text]] from a setting's choices, in the order on the TV."""
	return [[str(v), _t(element.description[v])] for v in element.choices]


def _dialoguri(sesiune):
	deschise = []
	curent = getattr(sesiune, "current_dialog", None)
	if curent is not None:
		deschise.append(curent)
	for x in getattr(sesiune, "dialog_stack", None) or []:
		deschise.append(x[0] if isinstance(x, tuple) else x)
	return deschise


def _inStandby():
	try:
		from Screens import Standby
		return Standby.inStandby is not None
	except Exception:
		return False


def _cautareInCurs(sesiune):
	"""refusal text when a channel scan is running on the receiver (scanare_web), otherwise None"""
	try:
		from . import scanare_web
	except Exception:
		return None
	try:
		return scanare_web._ocupat(sesiune)
	except Exception:
		return None


def ocupat(sesiune, acum=None):
	"""Refusal text when the page is not allowed to change video settings, otherwise None."""
	if sesiune is None:
		return _t("Interfața web nu are încă legătura cu ecranul receptorului. Așteaptă pornirea completă a receptorului, apoi încearcă din nou.")
	if _inStandby():
		return _t("Receptorul este în standby. Pornește-l din telecomandă, apoi încearcă din nou.")
	if _INCERCARE["activa"]:
		return _t("Un mod video nou se încearcă acum. Răspunde întâi la întrebarea de pe televizor sau din pagină.")
	for d in _dialoguri(sesiune):
		if type(d).__name__ in ECRANE_OCUPATE:
			return _t("Pe televizor e deschis ecranul Video sau asistentul de pornire. Închide-l, apoi încearcă din nou.")
	return _cautareInCurs(sesiune)


def _stareIncercare(S, acum):
	rez = {"activa": bool(_INCERCARE["activa"]), "secunde": 0, "intrebare": ""}
	if _INCERCARE["activa"]:
		rez["secunde"] = max(0, int(round(_INCERCARE["pana_la"] - acum)))
		rez["intrebare"] = _INCERCARE.get("intrebare") or ""
		if not _INCERCARE.get("video", True):
			# colors only: without response it is not saved, but YCbCr remains until the next boot
			rez["doarCulori"] = True
	if _ULTIMUL["mesaj"] and acum - _ULTIMUL["t"] <= ULTIMUL_S:
		rez["ultimul"] = {"mesaj": _ULTIMUL["mesaj"], "reusit": _ULTIMUL["reusit"]}
		if _ULTIMUL.get("repornire"):
			# "PC-like" colors only come after a reboot: the page shows the button
			rez["ultimul"]["repornire"] = True
	return rez


def _numaratoare(S, acum):
	"""row with the seconds of the ongoing prompt, same text as on TV (translated), or "" """
	if not _INCERCARE["activa"]:
		return ""
	secunde = max(0, int(round(_INCERCARE["pana_la"] - acum)))
	if not _INCERCARE.get("video", True):
		return S.colorCountdown(secunde)
	return S.countdownText(secunde)


def stare(V=None, S=None, sesiune=None, acum=None, reciteste=True):
	"""For GET /api/video: Settings > Video screen rows, with current values (tested ones, while a trial is
	running) and their choices."""
	V = _v(V)
	S = _s(S)
	acum = time.time() if acum is None else acum
	iesire = V.videoOutput
	element = V.configElement("hds_videomode")
	if iesire is None or element is None or not iesire.available("videomode"):
		return {"result": False, "message": _t("Ieșirea video a receptorului nu e pregătită.")}
	refuz = ocupat(sesiune, acum)
	if reciteste and refuz is None:
		# what the TV accepts, re-read (can be turned on after the receiver), like when opening the screen; not
		# while Settings > Video is open on the TV (its rows are built from the list at opening) or while a trial
		# is running
		V.updateModeChoices()
	moduri = S.screenModes()
	rata = V.configElement(V.VideoOutput.RATE_ATTR)
	rezolutie, frecventa = iesire.splitMode(moduri, element.value, bool(rata is not None and rata.value))
	rezolutii = V.resolutionChoices(moduri)
	frecvente = {}
	for grup, eticheta in rezolutii:
		frecvente[grup] = [[v, _t(e)] for v, e in iesire.rateRow(moduri, grup)]
	culori = []
	for nume, text in CULORI:
		el = V.configElement("hds_" + nume)
		if el is not None and iesire.available(nume):
			culori.append({"nume": nume, "eticheta": _t(text), "valoare": str(el.value), "alegeri": _alegeri(el)})
	zap = V.configElement(V.ZAP_ATTR)
	imagine43 = V.policyElement()
	imagine169 = V.policy169Element()
	culori_hdmi = None
	el = V.colorElement()
	if el is not None:
		hdmi = V.hdmiColors()
		# read-only (hdmi0_sink, ~0,2 ms on u57): the page asks every few seconds, and YCbCr is written by HdmiColors
		# views on their own timer, not by page requests
		primeste = hdmi.tvAccepts() if hdmi is not None else None
		culori_hdmi = {"eticheta": _t("Culorile pe HDMI"), "valoare": str(el.value), "alegeri": _alegeri(el),
			"descriere": V.colorDescription(primeste)}
	incercare = _stareIncercare(S, acum)
	if getattr(iesire, "startupModeError", "") and not incercare.get("ultimul"):
		incercare["ultimul"] = {"mesaj": iesire.startupModeError, "reusit": False}
	try:
		from Components.HdsSetariSunet import notaVolumMic, volumAcum
		nota = notaVolumMic(volumAcum())
	except ImportError:
		nota = ""
	return {
		"result": True,
		"nota_volum": nota,
		"simulare": bool(iesire.simulation),
		"rezolutii": [[g, e] for g, e in rezolutii],
		"rezolutie": rezolutie,
		"frecvente": frecvente,
		"frecventa": frecventa,
		"mod": element.value,
		"eticheta_mod": V.modeLabel(element.value),
		"culori": culori,
		"zapmode": None if zap is None else {"eticheta": _t("La schimbarea canalului"), "valoare": zap.value,
			"alegeri": _alegeri(zap), "descriere": V.zapDescription()},
		"imagine43": None if imagine43 is None else {"eticheta": V.policyRowText(), "valoare": imagine43.value,
			"alegeri": _alegeri(imagine43), "descriere": V.policyDescription()},
		"imagine169": None if imagine169 is None else {"eticheta": V.policy169RowText(), "valoare": imagine169.value,
			"alegeri": _alegeri(imagine169), "descriere": V.policy169Description()},
		"culori_hdmi": culori_hdmi,
		"poza_canal": _pozaStare(),
		"prima_imagine": _primaStare(),
		"video_content": _continutStare(),
		"hdmi_bandwidth": _hdmiStare(),
		"avertisment": S.rateWarning(),
		"incercare": incercare,
		"numaratoare": _numaratoare(S, acum),
		"ocupat": refuz,
	}


def _pozaElement():
	"""HDSatelit: config.av.hds_zap_poza (Components/HdsUltimaImagine.py, channel snapshot on change) or None; row is
	the same as in Settings > Video (Screens/VideoSetup.py pozaElement)"""
	try:
		from Components import HdsUltimaImagine
		return HdsUltimaImagine.config() if HdsUltimaImagine.oferit() else None
	except Exception:
		return None


def _pozaStare():
	el = _pozaElement()
	if el is None:
		return None
	from Components import HdsUltimaImagine
	return {"eticheta": _t(HdsUltimaImagine.ETICHETA), "valoare": "1" if el.value else "0",
		"alegeri": [["1", _t("yes")], ["0", _t("no")]], "descriere": _t(HdsUltimaImagine.DESCRIERE)}


def _primaElement():
	"""HDSatelit: config.av.hds_prima_imagine (Components/HdsPrimaImagine.py, first quick image) or None; row is
	the same as in Settings > Video (Screens/VideoSetup.py primaElement)"""
	try:
		from Components import HdsPrimaImagine
		return HdsPrimaImagine.config() if HdsPrimaImagine.oferit() else None
	except Exception:
		return None


def _primaStare():
	el = _primaElement()
	if el is None:
		return None
	from Components import HdsPrimaImagine
	return {"eticheta": _t(HdsPrimaImagine.ETICHETA), "valoare": "1" if el.value else "0",
		"alegeri": [["1", _t("yes")], ["0", _t("no")]], "descriere": _t(HdsPrimaImagine.DESCRIERE)}


def _cuMesaj(rez, reusit, mesaj):
	rez = dict(rez)
	rez.update({"result": bool(reusit), "message": mesaj})
	return rez


def _alegeValoare(element, text):
	for v in element.choices:
		if str(v) == text:
			return v
	return None


def seteaza(argumente, V=None, S=None, sesiune=None, configfile=None, acum=None, ceas=None):
	"""POST /api/video-set. All received values must exist, otherwise nothing changes. zapmode is written
	and saved immediately; a new video mode or color starts the trial, with the prompt on the TV."""
	V = _v(V)
	S = _s(S)
	acum = time.time() if acum is None else acum
	ceas = ceas or _ceasImplicit
	baza = stare(V, S, sesiune, acum, reciteste=False)
	if not baza["result"]:
		return baza
	if not any(k in argumente for k in ARGUMENTE):
		return _cuMesaj(baza, False, _t("Nu s-a trimis nicio setare."))
	refuz = ocupat(sesiune, acum)
	if refuz:
		return _cuMesaj(baza, False, refuz)
	iesire = V.videoOutput
	moduri = S.screenModes()
	noi = {}
	# resolution and frequency: together, or one of them relative to the current one (like on TV)
	if "rezolutie" in argumente or "frecventa" in argumente:
		rezolutie = argumente.get("rezolutie", baza["rezolutie"])
		if rezolutie not in [g for g, e in baza["rezolutii"]]:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (rezolutie[:MAX_VALOARE], _t("Resolution")))
		frecventa = argumente.get("frecventa")
		if frecventa is None:
			frecventa = iesire.rateAfterResolution(moduri, rezolutie, baza["frecventa"])
		lipit = iesire.joinMode(moduri, rezolutie, frecventa)
		if lipit is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (frecventa[:MAX_VALOARE], _t("Frecvență")))
		noi["hds_videomode"], noi[V.VideoOutput.RATE_ATTR] = lipit
		if V.configElement(V.VideoOutput.LOW_RATE_ATTR) is not None:
			noi[V.VideoOutput.LOW_RATE_ATTR] = frecventa == V.AUTO_RATE_2530
	for nume, text in CULORI:
		if nume in argumente:
			el = V.configElement("hds_" + nume)
			valoare = _alegeValoare(el, argumente[nume]) if el is not None and iesire.available(nume) else None
			if valoare is None:
				return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente[nume][:MAX_VALOARE], _t(text)))
			noi["hds_" + nume] = valoare
	zap = V.configElement(V.ZAP_ATTR)
	zap_nou = None
	if "zapmode" in argumente:
		zap_nou = _alegeValoare(zap, argumente["zapmode"]) if zap is not None else None
		if zap_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["zapmode"][:MAX_VALOARE], _t("La schimbarea canalului")))
	imagine43 = V.policyElement()
	imagine43_nou = None
	if "imagine43" in argumente:
		imagine43_nou = _alegeValoare(imagine43, argumente["imagine43"]) if imagine43 is not None else None
		if imagine43_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["imagine43"][:MAX_VALOARE], V.policyRowText()))
	imagine169 = V.policy169Element()
	imagine169_nou = None
	if "imagine169" in argumente:
		imagine169_nou = _alegeValoare(imagine169, argumente["imagine169"]) if imagine169 is not None else None
		if imagine169_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["imagine169"][:MAX_VALOARE], V.policy169RowText()))
	poza = _pozaElement()
	poza_nou = None
	if "poza_canal" in argumente:
		poza_nou = {"1": True, "0": False}.get(argumente["poza_canal"]) if poza is not None else None
		if poza_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["poza_canal"][:MAX_VALOARE], baza["poza_canal"]["eticheta"] if baza.get("poza_canal") else "poza_canal"))
	prima = _primaElement()
	prima_nou = None
	if "prima_imagine" in argumente:
		prima_nou = {"1": True, "0": False}.get(argumente["prima_imagine"]) if prima is not None else None
		if prima_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["prima_imagine"][:MAX_VALOARE], baza["prima_imagine"]["eticheta"] if baza.get("prima_imagine") else "prima_imagine"))
	culori = V.colorElement()
	culori_nou = None
	if "culori_hdmi" in argumente:
		culori_nou = _alegeValoare(culori, argumente["culori_hdmi"]) if culori is not None else None
		if culori_nou is None:
			return _cuMesaj(baza, False, _t("Alegerea „%s” nu există pentru „%s”.") % (argumente["culori_hdmi"][:MAX_VALOARE], _t("Culorile pe HDMI")))
	content = {key:el for key,label,el in _continutElements()}
	content_changes = []
	for key in ("auto_resolution", "deinterlace", "hdmi_bandwidth", "hdmi_4k_stabil", "game_mode"):
		if key in argumente:
			if key not in content or argumente[key] not in ("0", "1"):
				return _cuMesaj(baza, False, _t("This video setting is unavailable."))
			content_changes.append((content[key], argumente[key] == "1"))
	fisier = _fisierSetari(configfile)
	for element, value in content_changes:
		if element.value != value:
			element.value = value
			element.save()
			fisier.save()
	if zap_nou is not None and zap_nou != zap.value:
		zap.value = zap_nou             # the notifier writes it in the driver
		zap.save()
		fisier.save()
	if prima_nou is not None and prima_nou != prima.value:
		prima.value = prima_nou          # read at every zap
		prima.save()
		fisier.save()
	if poza_nou is not None and poza_nou != poza.value:
		poza.value = poza_nou            # module notifier: off = images deleted from memory
		poza.save()
		fisier.save()
	if imagine43_nou is not None and imagine43_nou != imagine43.value:
		imagine43.value = imagine43_nou   # the notifier writes it in the driver (policy); does not change HDMI format
		imagine43.save()
		fisier.save()
	if imagine169_nou is not None and imagine169_nou != imagine169.value:
		imagine169.value = imagine169_nou   # the notifier writes it in the driver (policy2); visible at the next movie or channel
		imagine169.save()
		fisier.save()
	for atribut, valoare in noi.items():
		el = V.configElement(atribut)
		if el is not None:
			el.value = valoare
	# "HDMI colors": YCbCr is written now (image changes immediately, so it prompts), RGB at next boot
	culori_scrise = False
	culori_text = None
	culori_repornire = False
	if culori_nou is not None and culori_nou != culori.value:
		culori.value = culori_nou
		hdmi = V.hdmiColors()
		if culori_nou == V.COLOR_YCBCR:
			incercat = hdmi.tryNow() if hdmi is not None else V.TRY_LATER
			culori_scrise = incercat == V.TRY_WRITTEN
			if incercat == V.TRY_TV:
				culori_text = S.colorTvText()
			elif incercat == V.TRY_LATER:
				culori_text = S.colorLaterText()
		elif hdmi is not None and hdmi.ycbcrNow():
			# RGB with YCbCr output now: applied only after a reboot, the page offers it
			culori_text = S.colorRestartQuestion(True)
			culori_repornire = True
	culori_schimbate = culori is not None and culori.isChanged()
	if not V.videoChanged():
		if culori_scrise:
			return _pornesteIntrebarea(V, S, sesiune, fisier, None, True, acum, ceas, video=False, culori=True,
				culori_scrise=True)
		if culori_schimbate:
			culori.save()
			fisier.save()
			# so an old trial message (red) does not remain on the page after a successful save
			mesaj = culori_text or _t("Salvat.")
			_noteaza(mesaj, True, acum, culori_repornire)
			return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), True, mesaj)
		rez = stare(V, S, sesiune, acum, reciteste=False)
		return _cuMesaj(rez, True, _t("Salvat.") if (zap_nou is not None or imagine43_nou is not None or imagine169_nou is not None or poza_nou is not None or prima_nou is not None) else _t("Setarea era deja aceasta."))
	inainte, pe_ecran = V.tryVideo(sesiune.nav)
	if pe_ecran is None:
		if culori_schimbate:
			culori.cancel()
		mesaj = _faraCulori(S, S.refusedText(), culori_scrise)
		_noteaza(mesaj, False, acum, culori_scrise)
		return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), False, mesaj)
	return _pornesteIntrebarea(V, S, sesiune, fisier, inainte, pe_ecran, acum, ceas, video=True,
		culori=culori_schimbate, culori_scrise=culori_scrise, culori_text=culori_text,
		culori_repornire=culori_repornire)


def _faraCulori(S, mesaj, culori_scrise):
	"""message after "No" or after a refused mode; when YCbCr was written for trial, with the reboot prompt (in the
	page, below it, the reboot button)"""
	if culori_scrise:
		mesaj = (mesaj + "\n" + S.colorRestartQuestion(False)).strip()
	return mesaj


def _noteaza(mesaj, reusit, acum=None, repornire=False):
	_ULTIMUL.update({"mesaj": mesaj, "reusit": reusit, "t": time.time() if acum is None else acum,
		"repornire": bool(repornire)})


def _pornesteIntrebarea(V, S, sesiune, fisier, inainte, pe_ecran, acum, ceas, video=True, culori=False,
		culori_scrise=False, culori_text=None, culori_repornire=False):
	"""prompt on TV (same as in Settings > Video) and fallback timer; video = new mode in
	trial, colors = "HDMI colors" changed (saved or canceled with the response)"""
	_INCERCARE["id"] += 1
	numar = _INCERCARE["id"]
	intrebare = S.confirmText(pe_ecran) if video else S.colorQuestion()
	_INCERCARE.update({"activa": True, "dlg": None, "inainte": inainte, "pana_la": acum + S.CONFIRM_SECONDS,
		"fisier": fisier, "intrebare": intrebare, "sesiune": sesiune, "V": V, "S": S, "video": video,
		"culori": culori, "culori_scrise": culori_scrise, "culori_text": culori_text,
		"culori_repornire": culori_repornire})
	try:
		from Screens.MessageBox import MessageBox
		# same prompt as in Settings > Video, with seconds remaining in text (VideoSetup.ModeQuestion);
		# for colors only, with their countdown row (colorCountdown)
		ecran = getattr(S, "ModeQuestion", None)
		optiuni = {"timeout": S.CONFIRM_SECONDS, "default": False}
		if ecran is not None and not video:
			optiuni["countdown"] = S.colorCountdown
		_INCERCARE["dlg"] = sesiune.openWithCallback(lambda raspuns=False: _raspuns(numar, raspuns),
			ecran or MessageBox, intrebare, MessageBox.TYPE_YESNO, **optiuni)
	except Exception as eroare:
		# without a prompt on the TV, a mode that no one can refuse from there is not kept
		_jurnal("intrebarea nu s-a deschis pe televizor: %s" % eroare)
		_raspuns(numar, False)
		return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), False, _ULTIMUL["mesaj"])
	try:
		_INCERCARE["ceas"] = ceas(S.CONFIRM_SECONDS + REZERVA_S, lambda: _laTermen(numar))
	except Exception as eroare:
		_jurnal("ceasul de rezerva: %s" % eroare)
	if video:
		_jurnal("incercare %d: %s%s, pe ecran acum: %s" % (numar, V.configElement("hds_videomode").value,
			" + YCbCr" if culori_scrise else "", pe_ecran))
	else:
		_jurnal("incercare %d: numai YCbCr" % numar)
	return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), True, intrebare)


def _raspuns(numar, raspuns):
	"""response to the prompt (from TV, page, or deadline); an old trial no longer changes anything"""
	if not _INCERCARE["activa"] or numar != _INCERCARE["id"]:
		return
	V, S = _INCERCARE["V"], _INCERCARE["S"]
	sesiune, fisier, inainte = _INCERCARE["sesiune"], _INCERCARE["fisier"], _INCERCARE["inainte"]
	video, culori = _INCERCARE.get("video", True), _INCERCARE.get("culori", False)
	culori_scrise, culori_text = _INCERCARE.get("culori_scrise", False), _INCERCARE.get("culori_text")
	culori_repornire = _INCERCARE.get("culori_repornire", False)
	_INCERCARE.update({"activa": False, "dlg": None, "ceas": None, "inainte": None, "video": True, "culori": False,
		"culori_scrise": False, "culori_text": None, "culori_repornire": False})
	el = V.colorElement() if culori else None
	if raspuns:
		if video:
			V.keepVideo(fisier, [el] if el is not None else [])
			mesaj = _t("Setarea video nouă a rămas.")
		else:
			if el is not None:
				el.save()
			fisier.save()
			mesaj = _t("Salvat.")
		if culori_text:
			mesaj += "\n" + culori_text
		_noteaza(mesaj, True, repornire=culori_repornire)
		_jurnal("incercare %d: pastrata" % numar)
	else:
		if video:
			V.cancelVideo(inainte, sesiune.nav, True)
		if el is not None:
			el.cancel()
		_noteaza(_faraCulori(S, S.notConfirmedText() if video else "", culori_scrise), False,
			repornire=culori_scrise)
		_jurnal("incercare %d: setarea de dinainte" % numar)


def _inchideIntrebarea(raspuns):
	"""closes the prompt on the TV with the given response, like the remote control key (same path, _response); if the
	window can no longer be closed (another window on top), the response is applied directly"""
	numar = _INCERCARE["id"]
	dlg = _INCERCARE["dlg"]
	try:
		if dlg is None:
			raise RuntimeError("fara fereastra")
		dlg.close(raspuns)
	except Exception as eroare:
		_jurnal("intrebarea de pe televizor nu s-a inchis (%s), raspunsul se aplica direct" % eroare)
	_raspuns(numar, raspuns)


def _laTermen(numar):
	if _INCERCARE["activa"] and numar == _INCERCARE["id"]:
		_jurnal("incercare %d: termenul a trecut fara raspuns" % numar)
		_inchideIntrebarea(False)


def raspunde(raspuns, V=None, S=None, sesiune=None, acum=None):
	"""POST /api/video-confirm (True response) and /api/video-return (False)."""
	V = _v(V)
	S = _s(S)
	acum = time.time() if acum is None else acum
	if not _INCERCARE["activa"]:
		rez = stare(V, S, sesiune, acum, reciteste=False)
		return _cuMesaj(rez, False, _t("Nu se încearcă acum niciun mod video."))
	_inchideIntrebarea(bool(raspuns))
	return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), True, _ULTIMUL["mesaj"])


def _repornireInCurs(sesiune):
	"""True when a recording or task is running: TryQuitMainloop then prompts on the TV"""
	try:
		if sesiune.nav.getRecordings():
			return True
	except Exception:
		pass
	try:
		from Components.Task import job_manager
		return bool(job_manager.getPendingJobs())
	except Exception:
		return False


def reporneste(V=None, S=None, sesiune=None, acum=None, ceas=None):
	"""POST /api/video-restart: receiver reboot, like "Yes" to the reboot prompt on TV (only a
	full reboot restores output to RGB). Opens TryQuitMainloop(2) on TV after REPORNIRE_S, so the response
	leaves first; with an ongoing recording TryQuitMainloop prompts there."""
	V = _v(V)
	S = _s(S)
	acum = time.time() if acum is None else acum
	ceas = ceas or _ceasImplicit
	baza = stare(V, S, sesiune, acum, reciteste=False)
	if not baza["result"]:
		return baza
	refuz = ocupat(sesiune, acum)
	if refuz:
		return _cuMesaj(baza, False, refuz)

	def deschide():
		from Screens.Standby import TryQuitMainloop
		sesiune.open(TryQuitMainloop, 2)
	intreaba = _repornireInCurs(sesiune)
	_INCERCARE["repornire"] = ceas(REPORNIRE_S, deschide)
	_ULTIMUL["repornire"] = False          # button disappears from the page
	_jurnal("repornirea receptorului ceruta din pagina%s" % (", cu intrebare pe televizor" if intreaba else ""))
	if intreaba:
		mesaj = _t("Merge o înregistrare sau o lucrare: răspunde la întrebarea de pe televizor.")
	else:
		mesaj = _t("Receptorul repornește. Pagina merge din nou după pornire.")
	return _cuMesaj(stare(V, S, sesiune, acum, reciteste=False), True, mesaj)


def argumente(request):
	"""Request arguments as text: {key: text}, only known keys, without token."""
	rez = {}
	for cheie, valori in (getattr(request, "args", None) or {}).items():
		if isinstance(cheie, bytes):
			cheie = cheie.decode("utf-8", "replace")
		if cheie not in ARGUMENTE:
			continue
		v = (valori or [b""])[0]
		if isinstance(v, bytes):
			v = v.decode("utf-8", "replace")
		rez[cheie] = str(v).strip()
	return rez


def rute(baza, resource, sesiune=None, V=None, S=None, configfile=None, ceas=None):
	"""Resources: ({name: resource under /api}, page resource). `baza` is HdsJsonResource from plugin.py; `sesiune` is a
	function that provides the enigma2 session."""

	def _ses():
		try:
			return sesiune() if sesiune is not None else None
		except Exception:
			return None

	class StareResource(baza):
		"""GET /api/video: read-only."""

		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(V, S, _ses()))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

	class _Schimba(baza):
		schimbaCeva = True

		def fa(self, a):
			raise NotImplementedError

		def render_POST(self, request):
			try:
				return self._raspunde(request, self.fa(argumente(request)))
			except Exception as eroare:
				return self._eroare(request, _t("Eroare pe receptor: %s") % eroare, 500)

		def render_GET(self, request):
			return self.render_POST(request)   # only with ?token= (scripts); from browser the gate requires POST

	class SeteazaResource(_Schimba):
		def fa(self, a):
			return seteaza(a, V, S, _ses(), configfile, ceas=ceas)

	class ConfirmaResource(_Schimba):
		def fa(self, a):
			return raspunde(True, V, S, _ses())

	class RevinoResource(_Schimba):
		def fa(self, a):
			return raspunde(False, V, S, _ses())

	class ReportesteResource(_Schimba):
		def fa(self, a):
			return reporneste(V, S, _ses(), ceas=ceas)

	class PaginaResource(resource.Resource):
		"""GET /video: "Video" page."""
		isLeaf = True

		def render_GET(self, request):
			return pagina(request)

	api = {
		b"video": StareResource(),
		b"video-set": SeteazaResource(),
		b"video-confirm": ConfirmaResource(),
		b"video-return": RevinoResource(),
		b"video-restart": ReportesteResource(),
	}
	return api, PaginaResource()


def pagina(request):
	"""Same gateway as /clock and /languages."""
	from . import plugin as P
	if not P._esteAdresaLocala(P._adresaClient(request)):
		request.setResponseCode(403)
		request.setHeader(b"content-type", b"text/plain; charset=utf-8")
		return _t("Acces permis doar din rețeaua locală.").encode("utf-8")
	P._anteteHtml(request)
	if P.PARAM_JETON in request.args and P._jetonValid(request):
		config_pagina = P._configPanou("", P._jetonConfigurat(), "")
	else:
		secret, browser = P._sesiuneDinCerere(request)
		if browser is None:
			return P._PAGINA_ASOCIERE.encode("utf-8")
		config_pagina = P._configPanou(P.csrfPentru(secret), "", browser.get("nume", ""))
	return pagina_text(P._STIL_COMUN, config_pagina).encode("utf-8", "replace")


def _drumMeniu(id_intrare):
	"""Path from TV to screen (meniu_web.drumHtml); module loaded alone, without package (tests from PC),
	has no menu, so it remains "Menu"."""
	try:
		from .meniu_web import drumHtml
	except ImportError:
		return "Meniu"
	return drumHtml(id_intrare)


def pagina_text(stil, config_pagina):
	return _traducePagina(PAGINA).replace("__STIL_COMUN__", stil).replace("__CONFIG__",
		config_pagina).replace("__DRUM_MENIU__",
		_drumMeniu("video_setup"))


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Video</title>
<style>__STIL_COMUN__
  main{max-width:760px;margin:0 auto;}
  h1{font-size:1.25rem;margin:0 0 14px;}
  .card{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:16px;margin:0 0 12px;}
  .rand{display:grid;grid-template-columns:1fr minmax(150px,300px);gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--bordura);}
  .rand:last-of-type{border-bottom:0;}
  .rand label{font-size:.98rem;}
  select{min-height:44px;padding:8px 10px;border-radius:8px;border:1px solid var(--bordura);background:#0f1216;color:var(--text);font:inherit;width:100%;}
  button{min-height:44px;padding:10px 14px;border-radius:8px;border:1px solid var(--bordura);background:#242a33;color:var(--text);font:inherit;cursor:pointer;}
  button.verde{background:var(--verde);border-color:var(--verde);color:#fff;}
  button:disabled{opacity:.5;cursor:default;}
  .butoane{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0 0;}
  .acum{font-size:1rem;line-height:1.45;margin:0;}
  #intrebare{font-size:1.2rem;font-weight:600;}
  .nota{color:var(--text-slab);font-size:.875rem;margin:6px 0 0;line-height:1.45;}
  .mesaj{margin:10px 0 0;line-height:1.45;font-size:.92rem;min-height:1.3em;}
  .eroare{color:#ffb4a8;}
  .atentie{color:#ffd28a;}
  .incercare{border-color:var(--galben);}
  .secunde{font-size:1rem;font-variant-numeric:tabular-nums;margin:6px 0;color:var(--text-slab);}
  .ascuns{display:none;}
  .rand.lat{grid-template-columns:1fr minmax(150px,420px);}
  @media (max-width:560px){ .rand, .rand.lat{grid-template-columns:1fr;} }
</style>
</head>
<body>
<main>
<h1>Video</h1>
<p class="mesaj" id="incarcare">Se citesc setările video ale receptorului...</p>
<div id="continut" class="ascuns">
  <section class="card incercare ascuns" id="incercare">
    <p class="acum" id="intrebare"></p>
    <p class="secunde" id="secunde"></p>
    <div class="butoane">
      <button type="button" class="verde" id="pastreaza">Păstrează</button>
      <button type="button" id="revino">Revino</button>
    </div>
  </section>
  <section class="card">
    <p class="acum">Acum: <span id="acum"></span></p>
    <div role="status" id="nota_volum"></div>
    <div class="rand">
      <label for="rezolutie">Rezoluție</label>
      <select id="rezolutie"></select>
    </div>
    <div class="rand">
      <label for="frecventa">Frecvență</label>
      <select id="frecventa"></select>
    </div>
    <div id="culori"></div>
    <div id="videoContent"></div>
    <p class="nota atentie" id="avertisment"></p>
    <div class="butoane"><button type="button" class="verde" id="incearca">Încearcă pe televizor</button></div>
    <p class="nota">Un mod nou se vede întâi pe televizor și rămâne numai dacă îl păstrezi, aici sau din telecomandă. Dacă televizorul rămâne negru, apasă Revino.</p>
  </section>
  <section class="card ascuns" id="cardCulori">
    <div class="rand lat">
      <label for="culoriHdmi" id="culoriEticheta">Culorile pe HDMI</label>
      <select id="culoriHdmi"></select>
    </div>
    <p class="nota" id="culoriDescriere"></p>
  </section>
  <section class="card ascuns" id="cardImagine43">
    <div class="rand lat">
      <label for="imagine43" id="imagine43Eticheta">Imaginea 4:3</label>
      <select id="imagine43"></select>
    </div>
    <p class="nota" id="imagine43Descriere"></p>
  </section>
  <section class="card ascuns" id="cardImagine169">
    <div class="rand lat">
      <label for="imagine169" id="imagine169Eticheta">Filmele mai late de 16:9</label>
      <select id="imagine169"></select>
    </div>
    <p class="nota" id="imagine169Descriere"></p>
  </section>
  <section class="card ascuns" id="cardZap">
    <div class="rand lat">
      <label for="zapmode" id="zapEticheta">La schimbarea canalului</label>
      <select id="zapmode"></select>
    </div>
    <p class="nota" id="zapDescriere"></p>
  </section>
  <section class="card ascuns" id="cardPrima">
    <div class="rand lat">
      <label for="primaImagine" id="primaEticheta">Prima imagine rapidă</label>
      <select id="primaImagine"></select>
    </div>
    <p class="nota" id="primaDescriere"></p>
  </section>
  <section class="card ascuns" id="cardPoza">
    <div class="rand lat">
      <label for="pozaCanal" id="pozaEticheta">Poza canalului la schimbare</label>
      <select id="pozaCanal"></select>
    </div>
    <p class="nota" id="pozaDescriere"></p>
  </section>
  <p class="nota">Aceleași setări sunt pe televizor, în __DRUM_MENIU__.</p>
  <p class="mesaj" id="mesaj"></p>
  <div class="butoane ascuns" id="cardRepornire"><button type="button" id="reporneste">Repornește receptorul</button></div>
</div>
</main>
<script>
var CFG = __CONFIG__;
var D = null;
var alegeriSchimbate = false;
var eraActiva = false;
function $(id){ return document.getElementById(id); }
function adresa(cale){
  if(!CFG.jeton){ return cale; }
  return cale + (cale.indexOf("?") === -1 ? "?" : "&") + "token=" + encodeURIComponent(CFG.jeton);
}
function cerere(cale, metoda, date){
  var optiuni = {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: {}};
  if(CFG.csrf){ optiuni.headers["X-HDS-CSRF"] = CFG.csrf; }
  if(date){
    optiuni.headers["Content-Type"] = "application/x-www-form-urlencoded";
    optiuni.body = date.toString();
  }
  return fetch(adresa(cale), optiuni).then(function(r){
    if(r.status === 401 && !CFG.jeton){ location.replace("/"); throw new Error("browser deconectat"); }
    return r.json().catch(function(){ return {result: false, message: "Receptorul a răspuns neașteptat (HTTP " + r.status + ")."}; });
  });
}
function mesaj(text, eroare){ var m = $("mesaj"); m.textContent = text || ""; m.classList.toggle("eroare", !!eroare); }
function umple(sel, alegeri, ales){
  sel.textContent = "";
  alegeri.forEach(function(a){
    var o = document.createElement("option");
    o.value = a[0]; o.textContent = a[1];
    sel.appendChild(o);
  });
  sel.value = ales;
}
function frecventePentru(rez){ return (D && D.frecvente && D.frecvente[rez]) || []; }
function alegeFrecventa(rez, veche, vecheText){
  // ca pe televizor: „Automat” ramane „Automat”, aceeasi frecventa (acelasi text, „60 Hz”) ramane, altfel prima
  var lista = frecventePentru(rez);
  for(var i = 0; i < lista.length; i++){ if(lista[i][0] === veche){ return veche; } }
  for(var j = 0; j < lista.length; j++){ if(lista[j][0] !== "auto" && lista[j][1] === vecheText){ return lista[j][0]; } }
  return lista.length ? lista[0][0] : "";
}
function randCuloare(c){
  var div = document.createElement("div"); div.className = "rand";
  var l = document.createElement("label"); l.htmlFor = "c_" + c.nume; l.textContent = c.eticheta;
  var s = document.createElement("select"); s.id = "c_" + c.nume; s.dataset.nume = c.nume;
  umple(s, c.alegeri, c.valoare);
  s.addEventListener("change", function(){ alegeriSchimbate = true; });
  div.appendChild(l); div.appendChild(s);
  return div;
}
function arata(d){
  $("nota_volum").textContent = d.nota_volum || "";
  D = d;
  var inc = d.incercare || {};
  $("incercare").classList.toggle("ascuns", !inc.activa);
  // numai intrebarea; ce se intampla fara raspuns spune randul secundelor, acelasi text ca pe televizor
  $("intrebare").textContent = (inc.intrebare || "").split("\\n")[0];
  $("secunde").textContent = inc.activa ? (d.numaratoare || "") : "";
  // pe telefon cartea intrebarii poate fi deasupra ecranului (s-a ales din cartea culorilor): adusa in ecran la
  // inceputul incercarii; la sfarsit, mesajul de jos si butonul de repornire (la capatul functiei, dupa ce se vede)
  if(inc.activa && !eraActiva){ $("incercare").scrollIntoView({block: "start", behavior: "smooth"}); }
  var sfarsit = !inc.activa && eraActiva;
  eraActiva = !!inc.activa;
  $("acum").textContent = d.eticheta_mod + (d.frecventa === "auto" ? ", automat după canal" : "") + (d.simulare ? " (simulare, fără driver video)" : "");
  if(!alegeriSchimbate || inc.activa){
    umple($("rezolutie"), d.rezolutii || [], d.rezolutie);
    umple($("frecventa"), frecventePentru(d.rezolutie), d.frecventa);
    var culori = $("culori"); culori.textContent = "";
    (d.culori || []).forEach(function(c){ culori.appendChild(randCuloare(c)); });
    alegeriSchimbate = false;
  }
  $("avertisment").textContent = d.avertisment || "";
  var blocat = !!(inc.activa || d.ocupat);
  ["rezolutie", "frecventa", "incearca", "zapmode", "imagine43", "imagine169", "culoriHdmi", "pozaCanal", "primaImagine"].forEach(function(id){ $(id).disabled = blocat; });
  if(d.culori_hdmi){
    $("cardCulori").classList.remove("ascuns");
    $("culoriEticheta").textContent = d.culori_hdmi.eticheta;
    if(document.activeElement !== $("culoriHdmi")){ umple($("culoriHdmi"), d.culori_hdmi.alegeri, d.culori_hdmi.valoare); }
    $("culoriDescriere").textContent = d.culori_hdmi.descriere || "";
  } else {
    $("cardCulori").classList.add("ascuns");
  }
  if(d.imagine43){
    $("cardImagine43").classList.remove("ascuns");
    $("imagine43Eticheta").textContent = d.imagine43.eticheta;
    if(document.activeElement !== $("imagine43")){ umple($("imagine43"), d.imagine43.alegeri, d.imagine43.valoare); }
    $("imagine43Descriere").textContent = d.imagine43.descriere || "";
  } else {
    $("cardImagine43").classList.add("ascuns");
  }
  if(d.imagine169){
    $("cardImagine169").classList.remove("ascuns");
    $("imagine169Eticheta").textContent = d.imagine169.eticheta;
    if(document.activeElement !== $("imagine169")){ umple($("imagine169"), d.imagine169.alegeri, d.imagine169.valoare); }
    $("imagine169Descriere").textContent = d.imagine169.descriere || "";
  } else {
    $("cardImagine169").classList.add("ascuns");
  }
  if(d.zapmode){
    $("cardZap").classList.remove("ascuns");
    $("zapEticheta").textContent = d.zapmode.eticheta;
    if(document.activeElement !== $("zapmode")){ umple($("zapmode"), d.zapmode.alegeri, d.zapmode.valoare); }
    $("zapDescriere").textContent = d.zapmode.descriere || "";
  } else {
    $("cardZap").classList.add("ascuns");
  }
  var hs = $("hdmiBandwidthState");
  if(!hs){hs=document.createElement("p");hs.id="hdmiBandwidthState";$("videoContent").appendChild(hs);}
  hs.textContent = d.hdmi_bandwidth ? d.hdmi_bandwidth.reason : "";
  (d.video_content || []).forEach(function(row){
    var id = "content_" + row.cheie, s = $(id);
    if(!s){
      var box = document.createElement("div"), label = document.createElement("label");
      box.className = "rand"; label.textContent = row.eticheta; label.htmlFor = id;
      if(row.descriere){var help=document.createElement("p");help.textContent=row.descriere;box.appendChild(help);}
      s = document.createElement("select"); s.id = id;
      s.addEventListener("change",function(){var q=new URLSearchParams();q.set(row.cheie,s.value);trimite("/api/video-set",q);});
      box.appendChild(label); box.appendChild(s); $("videoContent").appendChild(box);
    }
    s.disabled = blocat;
    if(document.activeElement !== s){umple(s,row.alegeri,row.valoare);}
  });
  if(d.prima_imagine){
    $("cardPrima").classList.remove("ascuns");
    $("primaEticheta").textContent = d.prima_imagine.eticheta;
    if(document.activeElement !== $("primaImagine")){ umple($("primaImagine"), d.prima_imagine.alegeri, d.prima_imagine.valoare); }
    $("primaDescriere").textContent = d.prima_imagine.descriere || "";
  } else {
    $("cardPrima").classList.add("ascuns");
  }
  if(d.poza_canal){
    $("cardPoza").classList.remove("ascuns");
    $("pozaEticheta").textContent = d.poza_canal.eticheta;
    if(document.activeElement !== $("pozaCanal")){ umple($("pozaCanal"), d.poza_canal.alegeri, d.poza_canal.valoare); }
    $("pozaDescriere").textContent = d.poza_canal.descriere || "";
  } else {
    $("cardPoza").classList.add("ascuns");
  }
  if(d.ocupat && !inc.activa){ mesaj(d.ocupat, true); }
  else if(inc.ultimul && !$("mesaj").dataset.fix){ mesaj(inc.ultimul.mesaj, !inc.ultimul.reusit && !inc.ultimul.repornire); }
  var repornire = !!(inc.ultimul && inc.ultimul.repornire && !inc.activa);
  $("cardRepornire").classList.toggle("ascuns", !repornire);
  $("reporneste").disabled = !!d.ocupat;
  if(sfarsit && repornire){ $("cardRepornire").scrollIntoView({block: "end", behavior: "smooth"}); }
  else if(sfarsit){ $("mesaj").scrollIntoView({block: "center", behavior: "smooth"}); }
}
function citeste(){
  return cerere("/api/video").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi setările video."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    arata(d);
  }).catch(function(){ $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."; });
}
function trimite(cale, q){
  mesaj("Se trimite...");
  $("mesaj").dataset.fix = "1";
  return cerere(cale, "POST", q).then(function(d){
    // cat merge o incercare, intrebarea e deja in chenarul de sus: jos nu se mai scrie a doua oara
    var inCurs = d.result && d.incercare && d.incercare.activa;
    var ultimul = d.incercare && d.incercare.ultimul;
    mesaj(inCurs ? "" : d.message, !d.result && !(ultimul && ultimul.repornire));
    if(d.rezolutii){ alegeriSchimbate = false; arata(d); }
    // o salvare directa care cere repornirea (RGB cu iesirea YCbCr): mesajul si butonul adusi in ecran
    if(!inCurs && ultimul && ultimul.repornire && d.message === ultimul.mesaj){
      $("cardRepornire").scrollIntoView({block: "end", behavior: "smooth"});
    }
    setTimeout(function(){ delete $("mesaj").dataset.fix; }, 4000);
  }).catch(function(){ mesaj("Receptorul nu răspunde.", true); });
}
$("rezolutie").addEventListener("change", function(){
  alegeriSchimbate = true;
  var sel = $("frecventa");
  var vecheText = sel.selectedIndex >= 0 ? sel.options[sel.selectedIndex].textContent : "";
  umple(sel, frecventePentru($("rezolutie").value), alegeFrecventa($("rezolutie").value, sel.value, vecheText));
});
$("frecventa").addEventListener("change", function(){ alegeriSchimbate = true; });
$("incearca").addEventListener("click", function(){
  var q = new URLSearchParams();
  q.set("rezolutie", $("rezolutie").value);
  q.set("frecventa", $("frecventa").value);
  Array.prototype.forEach.call(document.querySelectorAll("#culori select"), function(s){ q.set(s.dataset.nume, s.value); });
  trimite("/api/video-set", q);
});
$("zapmode").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("zapmode", $("zapmode").value);
  trimite("/api/video-set", q);
});
$("primaImagine").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("prima_imagine", $("primaImagine").value);
  trimite("/api/video-set", q);
});
$("pozaCanal").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("poza_canal", $("pozaCanal").value);
  trimite("/api/video-set", q);
});
$("imagine43").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("imagine43", $("imagine43").value);
  trimite("/api/video-set", q);
});
$("imagine169").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("imagine169", $("imagine169").value);
  trimite("/api/video-set", q);
});
$("culoriHdmi").addEventListener("change", function(){
  var q = new URLSearchParams(); q.set("culori_hdmi", $("culoriHdmi").value);
  trimite("/api/video-set", q);
});
$("pastreaza").addEventListener("click", function(){ trimite("/api/video-confirm", new URLSearchParams()); });
$("revino").addEventListener("click", function(){ trimite("/api/video-return", new URLSearchParams()); });
$("reporneste").addEventListener("click", function(){
  $("cardRepornire").classList.add("ascuns");
  trimite("/api/video-restart", new URLSearchParams());
});
function bucla(){
  citeste().then(function(){
    var activa = D && D.incercare && D.incercare.activa;
    setTimeout(bucla, activa ? 1000 : 5000);
  });
}
bucla();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Video"),
		N_("Se citesc setările video ale receptorului..."),
		N_("Păstrează"),
		N_("Revino"),
		N_("Acum: <span id=\"acum\"></span>"),
		N_("Rezoluție"),
		N_("Frecvență"),
		N_("Încearcă pe televizor"),
		N_("Un mod nou se vede întâi pe televizor și rămâne numai dacă îl păstrezi, aici sau din "
			"telecomandă. Dacă televizorul rămâne negru, apasă Revino."),
		N_("Culorile pe HDMI"),
		N_("Imaginea 4:3"),
		N_("La schimbarea canalului"),
		N_("Aceleași setări sunt pe televizor, în __DRUM_MENIU__."),
		N_("Repornește receptorul"),
		# 0.7.4 (h2 batch of translations): template texts missing from the list
		N_("Prima imagine rapidă"),
		N_("Poza canalului la schimbare"),
		# 0.7.5 (FTF): movies wider than 16:9 (policy2)
		N_("Filmele mai late de 16:9"),
	),
	"js": (
		N_("browser deconectat"),
		N_("Receptorul a răspuns neașteptat (HTTP"),
		N_(", automat după canal"),
		N_("(simulare, fără driver video)"),
		N_("Receptorul nu a putut citi setările video."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
		N_("Se trimite..."),
		N_("Receptorul nu răspunde."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
