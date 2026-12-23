# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsSoftCsa.py: status of software decryption for CSA-ALT channels (0.7.4), for Python.
#
# Decryption is handled by the kernel (lib/dvb/csasession.h, lib/dvb/cahandler.h): channels with ICAM (Sky Deutschland, CAID 098C
# / 098D / 09F0, CSA-ALT algorithm, which the receiver's hardware descrambler does not know) are decrypted with libdvbcsa, and keys
# are provided by the access module via the /tmp/.listen.camd.socket slot, using the 3 protocol (in module
# configuration "pmt_mode = 6" and "extended_cw_api = 1"). The channel then plays like any other: direct zap, guide, timeshift.
#
# status(): kernel dictionary (enigma.hdsSoftCsaStare), with empty values when the binary lacks SoftCSA:
#   library / version: libdvbcsa loaded and its version; receiver:
#   kernel registration knows decryption on this receiver (on all: HiSilicon on its path, others, Broadcom ARM and MIPS,
#     on the usual one from lib/base/filepush.cpp); client / protocol /
#   module / extended: a module linked on the new slot, its protocol, its text (SERVER_INFO), if it announces extended
#     control words; ready: software decryption
#   can proceed (library + module with 3 protocol and extended words); connection / proven: module link
#   number (one extra for each link) and whether the module has already provided control words via the slot since linking
#     (then it provides CSA-ALT; a module with 3 protocol does not necessarily provide them); words,
#   ecm, decrypted, cancelled, keys, active: counters (for tests). ready():
# only yes / no response (Components/HdsStreamRelay.py: CSA-ALT channels no longer pass through the relay).
# canalCsaAlt(ref): 2 (control words received via slot for the channel), 1 (ECM says CSA-ALT), 0 (not CSA-ALT), -1
#   (unknown), what the kernel found on this receiver since startup.
# textStare(_): row for "About image" (Screens/Information.py, therefore also web page /information/about).
#
# MODULE THAT DOES NOT KNOW ICAM (11.11.2026, test on SF8008): OSCam, OSCam-emu, and NCam link with 3 protocol and provide
# picture on Sky Deutschland; OSCam-smod does not (without 3 protocol, and its relay does not decrypt ICAM), and the user sees a
# black screen. With such a module, the kernel does not start the ECM monitor (servicedvb.cpp, SoftCSA negated), so
# hdsSoftCsaCanal outputs -1 for channels previously viewed with another module: the true sign is the CAIDs from the PMT
# (the same as when passing through the relay alone, Components/HdsStreamRelay.potrivireCaid with config.misc.hds_streamrelay_icam_caid).
# Without any module name in the code: it only looks at
#   SoftCSA status. canalIcam(ref, caids): channel is ICAM (kernel memory, otherwise all CAIDs from the chosen family);
#   canalIcamFaraSoftCsa(ref, caids): receiver knows SoftCSA, but is not ready now (started module is not linked
#     with 3 protocol and extended words), and the channel is ICAM: TEXT_ICAM_CANAL text is the reason for the black
#   screen; randModul(_, running): row in module screen (Screens/CamSetup.py) and module web page
#     (acces_conditionat_web.py), only when a module is running and SoftCSA is not ready; otherwise "".
#
# The top part imports nothing from enigma2 (PC probes); the link with the kernel has late import.

GOL = {"biblioteca": 0, "receptor": 0, "versiune": "", "client": 0, "protocol": -1, "modul": "", "extins": 0, "gata": 0,
	"cuvinte": 0, "ecm": 0, "descifrate": 0, "anulate": 0, "chei": 0, "active": 0, "conexiune": 0, "dovedit": 0, "cale_biblioteca": "", "lot": 0, "diagnostic": 0}
GOL.update({"anulate_fara_cheie": 0, "anulate_payload_invalid": 0, "anulate_start_video": 0, "anulate_decodor": 0, "oprita": 0})


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXT_LIPSESTE = N_("lipsește (fără libdvbcsa)")
TEXT_OPRITA = N_("oprită din setări")
TEXT_ALT_RECEPTOR = N_("nu e încă pe acest model de receptor")
TEXT_GATA = N_("SoftCSA activ, libdvbcsa instalat; modulul de acces este pregătit.")
TEXT_FARA_EXTINSE = N_("The active access module does not provide the required keys")
TEXT_FARA_MODUL = N_("Ready, waiting for a compatible access module")
# the black ICAM channel with a module that does not decrypt it (the reason for the black screen) and the row from the module screen;
# module names stay only in text (requested by Eduard, 11.11.2026), not in code
TEXT_ICAM_CANAL = N_("Canalul folosește ICAM (Sky Deutschland), iar modulul de acces pornit nu îl poate descifra. Alege OSCam, OSCam-emu sau NCam în ecranul modulelor.")
TEXT_ICAM_MODUL = N_("Canalele ICAM (Sky Deutschland) nu se descifrează cu modulul pornit: pentru ele alege OSCam, OSCam-emu sau NCam.")
TEXT_PROFIL_SOCKET = N_("SoftCSA nu este pregătită: verifică pmt_mode = 6 în secțiunea [dvbapi] a modulului.")
TEXT_PROFIL_EXTINS = N_("SoftCSA nu este pregătită: modulul trebuie să anunțe protocolul 3 și extended_cw_api = 1.")
TEXT_FAPTA_MODULE = N_("Deschide modulele de acces")
TEXT_DMX = N_("DmxCsa %s este pregătit.")
TEXT_DMX_ACTIV = N_("DmxCsa %s descifrează acum.")


def stareDmxCsa(radacina=""):
	"""Only sysfs. A demux with number zero is also active."""
	def citeste(nume):
		with open(radacina + "/sys/module/dmxcsa/" + nume, encoding="ascii", errors="replace") as f:
			return f.read(128).strip()
	try:
		if citeste("initstate") != "live":
			return {}
		versiune = citeste("version")
		if not versiune:
			return {}
		return {"dmxcsa": True, "dmxcsa_versiune": versiune, "dmxcsa_activ": bool(citeste("active"))}
	except OSError:
		return {}


def initDescifrare(misc, cfg, nucleu, radacina=""):
	"""Same key in settings. Active mode fixed at boot, not when scrolling through list."""
	alege = getattr(nucleu, "hdsAlegeDmxCsa", None)
	if alege and stareDmxCsa(radacina):
		class Descifrare(cfg.ConfigSelection):
			def fromstring(self, val):
				if val == "dmxcsa":
					return val
				return "true" if cfg.ConfigYesNo().fromstring(val) else "false"

		misc.hds_softcsa = Descifrare([("true", "SoftCSA"), ("dmxcsa", "DmxCsa"), ("false", _("Oprit"))], default="true")
		misc.hds_softcsa_pornire = cfg.NoSave(cfg.ConfigYesNo(default=misc.hds_softcsa.value == "true"))
	else:
		misc.hds_softcsa = cfg.ConfigYesNo(default=True)
		if misc.hds_softcsa.saved_value == "dmxcsa":
			misc.hds_softcsa.value = True
			misc.hds_softcsa.save()
			print("[HdsSoftCsa] DmxCsa indisponibil, revin la SoftCSA")
	if alege:
		alege(misc.hds_softcsa.value == "dmxcsa")


def _nucleu():
	try:
		import enigma
	except ImportError:
		return None
	return enigma


def stare(nucleu=None):
	"""Status from the kernel; EMPTY (copy) when the binary does not know SoftCSA or reading fails."""
	n = nucleu if nucleu is not None else _nucleu()
	f = getattr(n, "hdsSoftCsaStare", None) if n is not None else None
	rez = dict(GOL)
	rez["oprita"] = not optimizare("hds_softcsa")
	if f is None:
		return rez
	try:
		d = f()
	except Exception as e:
		print("[HdsSoftCsa] starea nu se citeste: %r" % (e,))
		return rez
	if isinstance(d, dict):
		for k in rez:
			if k in d:
				rez[k] = d[k]
		if d.get("dmxcsa"):
			rez.update(stareDmxCsa())
	return rez


def optimizare(nume):
	"""CAS3 options, Yes from factory; late import for PC probes."""
	try:
		from Components.config import config
		val = getattr(config.misc, nume).value
		if nume == "hds_softcsa" and isinstance(val, str):
			return bool(config.misc.hds_softcsa_pornire.value)
		return bool(val)
	except Exception:
		return True


def serviciu(ref, nucleu=None):
	"""ECM, words and progress only for the requested service, without reader data."""
	n = nucleu if nucleu is not None else _nucleu()
	f = getattr(n, "hdsAccesServiciu", None) if n is not None else None
	if f is None or not ref:
		return {}
	try:
		text = ref if isinstance(ref, str) else ref.toString()
		d = f(text)
		return dict(d) if isinstance(d, dict) else {}
	except Exception:
		return {}


def gata(nucleu=None):
	return bool(stare(nucleu).get("gata"))


def canalCsaAlt(ref, nucleu=None):
	"""2 words came for the channel, 1 the channel is CSA-ALT, 0 it is not, -1 unknown (unseen since startup, old binary)."""
	n = nucleu if nucleu is not None else _nucleu()
	f = getattr(n, "hdsSoftCsaCanal", None) if n is not None else None
	if f is None or not ref:
		return -1
	try:
		return int(f(ref if isinstance(ref, str) else ref.toString()))
	except Exception:
		return -1


def textStare(traducere=None, s=None):
	"""Status row for the user, in Romanian (translation via `traducere`, usually _)."""
	t = traducere or (lambda x: x)
	if s is None:
		s = stare()
	versiune = s.get("versiune") or "?"
	if s.get("dmxcsa"):
		return t(TEXT_DMX_ACTIV if s.get("dmxcsa_activ") else TEXT_DMX) % s["dmxcsa_versiune"]
	if s.get("oprita"):
		return t(TEXT_OPRITA)
	if not s.get("receptor"):
		return t(TEXT_ALT_RECEPTOR)
	if not s.get("biblioteca"):
		return t(TEXT_LIPSESTE)
	if s.get("gata"):
		return t(TEXT_GATA)
	if s.get("client") and int(s.get("protocol") or 0) >= 3:
		return t(TEXT_FARA_EXTINSE)
	return t(TEXT_FARA_MODUL)


def _caidIcam():
	"""Chosen ICAM CAIDs (config.misc.hds_streamrelay_icam_caid, Components/HdsStreamRelay.caidDinText); without settings
	(tests on PC) the factory ones."""
	try:
		from Components import HdsStreamRelay as SR
	except ImportError:
		import HdsStreamRelay as SR
	text = ""
	try:
		from Components.config import config
		text = config.misc.hds_streamrelay_icam_caid.value
	except Exception:
		pass
	return SR, SR.caidDinText(text)


def canalIcam(ref, caids, nucleu=None, alese=None):
	"""True when the channel is ICAM: the kernel saw it as CSA-ALT since startup, otherwise it has a chosen CAID and all its
	CAIDs are from the family of chosen ones (Videoguard 0x09; simulcrypt with other systems no, that can be seen directly)."""
	if canalCsaAlt(ref, nucleu) >= 1:
		return True
	try:
		SR, implicite = _caidIcam()
		return SR.potrivireCaid(caids or [], alese if alese is not None else implicite) == 1
	except Exception as e:
		print("[HdsSoftCsa] CAID-urile ICAM nu se citesc: %r" % (e,))
		return False


def _softCsaLipseste(s):
	"""The receiver knows SoftCSA (library loaded), but decryption is not ready now."""
	return bool(s.get("receptor")) and bool(s.get("biblioteca")) and not s.get("gata")


def canalIcamFaraSoftCsa(ref, caids, nucleu=None, s=None, alese=None):
	"""True when the channel is ICAM and SoftCSA is not ready (the started module does not know the 3 protocol with extended words,
	or no module): the reason for the black screen is TEXT_ICAM_CANAL. Without SoftCSA in binary: False (the text would be wrong)."""
	if s is None:
		s = stare(nucleu)
	if not _softCsaLipseste(s):
		return False
	return canalIcam(ref, caids, nucleu, alese)


def randModul(traducere=None, ruleaza=True, s=None, nucleu=None):
	"""Row for the module screen and web page: TEXT_ICAM_MODULE when a module is running and SoftCSA is not ready, otherwise ""
	(without a started module the row says nothing: "About image" already shows the SoftCSA status)."""
	if not ruleaza:
		return ""
	if s is None:
		s = stare(nucleu)
	if s.get("dmxcsa"):
		return textStare(traducere, s)
	if not _softCsaLipseste(s):
		return ""
	t = traducere or (lambda x: x)
	if not s.get("diagnostic"):
		return t(TEXT_ICAM_MODUL)
	if s.get("client"):
		return t(TEXT_PROFIL_EXTINS)
	return t(TEXT_PROFIL_SOCKET)
