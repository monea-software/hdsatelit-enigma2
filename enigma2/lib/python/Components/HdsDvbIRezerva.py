# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsDvbIRezerva: automatic fallback to internet when satellite is not received and return to satellite when it returns, plus
# the message for DVB-I channels blocked for the user's country.
#
# How it works (a beat at BATAIE_MS on the enigma2 thread, started by the DVB-I plugin at session start):
#   - on a satellite channel that also has an internet variant (Components/HdsDvbIDate.legaturaRef) and with the
#     "Auto-switch to internet" setting turned on, tuner without signal for PRAG_S consecutive seconds, with antenna off =>
#     program switches to the channel's internet address (same list, same service), with the channel name in the reference (bar
#     shows name, not .mpd address) and a short message. The remembered channel remains the satellite one;
#   - as long as the antenna is moving, it does not switch to internet: signal is missing because the antenna hasn't arrived, not
#     because the satellite isn't received. Rotation in progress on the program's tuner, according to the kernel (Medium.rotation,
#     lib/dvb/sec.cpp): motor running (from SET_ROTOR_MOVING until stop, including holding on 18 V and waiting for signal
#     from the end), command noted and motor not yet started (signal test with antenna in place and stops before the command;
#     after a caught test the state remains so until the next command, that's why at most ROTIRE_ANUNTATA_S is believed
#     from first sight) or a return move (below). The PRAG_S count starts again after the motor stops: the switch comes
#     only if, even with the antenna stopped, the satellite is still not received. On a tuner without a motor (or on an
#     image without kernel functions) everything remains as before;
#   - as long as the internet works, the channel's transponder is tried on the free tuner, WITHOUT motor
#     command (HdsMotorTuner.acordFaraMotor, like the return check), at PASI_S; caught by CATCHES in a row => program
#     returns to satellite;
#   - antenna rule (15.10): antenna does not rotate often; first check on other transponders of the same satellite. On
#     a receiver with a motor, the return (Components/HdsMotorPozitie.py) sees the replaced program as the tuner's
#     program, without signal (programInlocuit, refSatelit, esteRefRezerva): reference check works while the image comes
#     from the internet (tuner is free, so nothing stops); if no reference is caught, the return requests the satellite
#     program back (predaSatelitului: internet stops, and the check tuner puts the satellite channel back, so the
#     kernel sends the motor command as before). Rotation steps remain those of the return; while a rotation is
#     in progress, it does not switch to internet here;
#   - a user zap, standby, or setting shutdown stop everything without another zap;
#   - a DVB-I channel started (from DVB-I bouquet or via fallback) and blocked for the user's country (home test:
#     Components/HdsDvbIIncercare, 403/451/401) => message with key to VPN setting (Screens/HdsDvbI.HdsDvbIOprit),
#     at most once per MESAJ_PAUZA_S per channel; a test older than REINCERCARE_S is performed again at startup.
#
# Variants of the same channel on the same satellite (Components/HdsVarianteCanal.py: different transponder, different SID, SD
# / HD, encrypted / unencrypted; in lists only one is shown): on the same clock, BEFORE internet fallback,
#   - satellite program does not work (black screen verdict, Components/HdsEcranNegru: no signal, empty frequency,
#     moved station, no PMT, encrypted undecrypted, no image; radio and a bar without tracker: no signal for PRAG_S
#     seconds) at least PRAG_VARIANTA_S seconds => program switches SILENTLY to the next untried variant, in
#     list order (those on the same transponder skip when the fault is the transponder's: no signal, empty frequency).
#     No variant works: back to the first, until next zap (from there the switch to internet can start);
#   - A variant is pending, the black screen message is hidden (variantaUrmeaza); the variant providing image
#     for PRAG_MERGE_S seconds and the failed one are noted (HdsVarianteCanal.noteaza), so the list shows the working
#     one next time;
#   - Like internet: the remembered channel, history, and bouquet numbers remain the user's (playService direct); OK
#     in the list on the replaced channel does not restart it (inlocuitDe); antenna rotation, return, and standby
#     stop the switch; a variant chosen by the user in MENU ("Other variants") is not replaced until the next zap;
#   - DVJ (15.11.2026, AS30): encrypted channel and nothing to decrypt (no CI module in slot, no access module running,
#     none selected that is still starting: Mediu.faraModul) => encrypted variants (per lamedb) are no longer attempted,
#     only unencrypted ones. Previously, the user with PRO TV HD at startup waited ~30 s at each boot as the reserve
#     cycled through the three PRO TV variants, all encrypted. A module started later decrypts the tuned channel
#     automatically, and at the next zap, the variants are attempted again;
#   - DVR (15.11.2026, after RDS 15caf6979 which handled only the tuner at 0%): a transponder that drops with "no signal"
#     stays dead until the next zap (variants on it are not retried, not even after a variant from another transponder).
#     After MORTI_SATELIT dead transponders of the satellite (variants are on the same satellite) the rest are not
#     retried: the user no longer waits ~40 s at zap, but ~18 s, then the internet comes. Polarization matters (Mediu.polarizari,
#     after LNB voltage: H and L on 18 V, V and R on 13 V): when all dead transponders are on a single polarization
#     (e.g., H dead and V alive, as on Octagon), variants on the other polarization are retried until one of those
#     also drops. Without known polarization: after two dead transponders, nothing.
#
# The link with enigma2 is in Mediu (replaced in PC tests); the logic is in Paznic. DVB
# variants require hds_variante_singure (No); DVB-I reserve remains separate (Yes).
from __future__ import absolute_import, unicode_literals

import sys
import threading
import time

BATAIE_MS = 2000
PRAG_S = 6                    # Satellite without signal for so many seconds: internet (No signal from the bar appears
# at 4 s) motor command noted by the kernel and motor not yet started: signal test (16 x 250 ms) with tone, voltage, and
# its pauses, plus a heartbeat; an older state (test caught, sequence interrupted) no longer stops the transition
ROTIRE_ANUNTATA_S = 15
PASI_S = (20, 40, 60, 120, 300)   # channel transponder attempts while internet is running, then at 300 s
PRINDERI = 2                  # consecutive signal readings for return
ASTEPTARE_PROBA_S = 8         # how long to wait for signal during an attempt
MESAJ_PAUZA_S = 30 * 60       # same channel stopped by country: message at most once in this time
REINCERCARE_S = 10 * 60       # at DVB-I channel startup, an attempt older than this is performed again DRM1:
# not even on the internet variant encrypted with DRM (Components/HdsDvbIIncercare.DRM): the receiver cannot play it
STARI_FARA_TRECERE = ("oprit_tara", "adresa_moarta", "drm")
# variants: black screen verdicts (Components/HdsEcranNegru) after which the program switches to another variant
PRAG_VARIANTA_S = 2           # verdict lasts this many seconds (with message hidden while a variant is pending)
PRAG_MERGE_S = 12             # variant started by reserve without any verdict for this many seconds: noted as good
CODURI_VARIANTA = ("fara_semnal", "frecventa_goala", "post_mutat", "fara_pmt", "criptat", "fara_imagine")
CODURI_TRANSPONDER = ("fara_semnal", "frecventa_goala")   # transponder fault: its variants are skipped
# DVJ: "nothing decrypts" is read again after this many seconds (modules, CI slots, /proc); a selected module is
# considered "starting" for this many seconds from reserve startup (its script may start the process after enigma2)
MODUL_TINUT_S = 15
MODUL_PORNIRE_S = 120
# DVR: this many dead satellite transponders with "no signal" in the same attempt sequence stop the variants
MORTI_SATELIT = 2
ISTORIC_SEMNAL_S = 30 * 60
MAX_TP_FARA_SEMNAL = 128
# polarization -> LNB voltage providing it (circular left as horizontal, right as vertical)
TENSIUNE_POLARIZARE = {"H": "H", "L": "H", "V": "V", "R": "V"}
TIPURI_RADIO = (2, 10)


def N_(text):
	return text


T_PE_INTERNET = N_("Satelitul nu se recepționează: %s merge acum de pe internet.")
T_INAPOI = N_("Satelitul se recepționează din nou: %s merge iar de pe satelit.")
T_REFUZ = N_("Accesul la canal a fost refuzat")
T_REFUZ_TEXT = N_("%s: serverul a refuzat accesul (HTTP %d). Codul nu spune singur cauza: poate fi contul, adresa sau o restricție a sursei. Receptorul oprește încercările repetate; poți alege din nou canalul după schimbarea accesului.")
T_OPRIT = N_("Canalul e oprit pentru țara ta")
T_OPRIT_TEXT = N_("%s nu se poate vedea de pe internet de aici: televiziunea a răspuns cu codul %d (acces oprit). Îl poți vedea cu VPN-ul receptorului pornit, cu o adresă din %s. După pornirea VPN-ului, canalul se încearcă din nou singur.")
T_OPRIT_REZERVA = N_("Satelitul nu se recepționează, iar %s nu se poate vedea de pe internet de aici: televiziunea a răspuns cu codul %d (acces oprit). Îl poți vedea cu VPN-ul receptorului pornit, cu o adresă din %s.")
T_MOARTA = N_("Adresa canalului nu mai răspunde")
T_MOARTA_TEXT = N_("%s nu se poate vedea de pe internet: adresa lui din lista DVB-I nu mai răspunde (cod %d). Lista se reîncarcă singură din oră în oră; dacă televiziunea pune o adresă nouă, canalul merge iar.")
T_TARA_LISTEI = N_("țara listei")
T_VPN_NAVIGATOR = N_("Acum VPN-ul duce numai navigatorul: în setarea VPN, la Ce trece prin VPN, alege tot traficul.")


def _t(text):
	try:
		return _(text)
	except NameError:
		return text


def cheie(ref):
	"""reference without name, with fields as numbers and decoded path: same for our written text and for the
	kernel's toString() (which encodes it again in its own way); () for an empty reference"""
	p = (ref or "").split(":")
	if len(p) < 10:
		return ()
	campuri = []
	for x in p[:10]:
		try:
			campuri.append(int(x, 16))
		except ValueError:
			campuri.append(x.lower())
	cale = p[10] if len(p) > 10 else ""
	for cod, car in (("%3a", ":"), ("%3A", ":"), ("%20", " "), ("%25", "%")):
		cale = cale.replace(cod, car)
	return tuple(campuri) + (cale,)


def acelasi(a, b):
	return bool(a) and bool(b) and cheie(a) == cheie(b)


def canalDvb(ref):
	"""Live DVB channel; a movie may have type 1, but has a path."""
	k = cheie(ref)
	return len(k) == 11 and k[0] == 1 and not k[10] and not k[1]


def transponderRef(ref):
	""""ns:tsid:onid" (hex, no leading zeros) of a DVB reference, like HdsVarianteCanal.Varianta.tpk; "" otherwise"""
	k = cheie(ref)
	if len(k) < 10:
		return ""
	try:
		return "%x:%x:%x" % (k[6], k[4], k[5])
	except TypeError:
		return ""


# ------------------------------------------------------------------ link with enigma2
class Mediu(object):
	"""Everything enigma2 touches; PC tests yield a false one using the same methods."""

	def __init__(self, sesiune=None):
		self.sesiune = sesiune
		self._inceput = time.monotonic()
		self._modul = {"t": None, "rez": None}

	def acum(self):
		return time.monotonic()

	def varianteSingure(self):
		"""Automatic replacement is stopped until the user starts it."""
		try:
			from Components import HdsListaSetari  # noqa: F401  (sets the setting, if the list has not been opened yet)
			from Components.config import config
			return bool(config.usage.hds_variante_singure.value)
		except Exception:
			return False

	def generatieZap(self):
		return getattr(self._nav(), "hdsGeneratieZap", 0)

	def schimbarePermisa(self):
		"""Does not consume resources and does not change playback during other activities."""
		try:
			if self.standby() or self.sesiune is None or getattr(self.sesiune, "pipshown", False):
				return False
			nav = self._nav()
			if nav is None or nav.getRecordings():
				return False
			service = nav.getCurrentService()
			ts = service and service.timeshift()
			return not (ts and ts.isTimeshiftActive())
		except Exception:
			return False

	def _nav(self):
		try:
			import NavigationInstance
			return NavigationInstance.instance
		except Exception:
			return None

	def refCurent(self):
		nav = self._nav()
		try:
			ref = nav and nav.getCurrentlyPlayingServiceReference()
			return ref.toString() if ref is not None and ref.valid() else ""
		except Exception:
			return ""

	def semnal(self):
		"""(slot, locked) for the current program; (-1, None) when not on a tuner or cannot be read"""
		try:
			from Components import HdsMotorTuner as T
			serviciu = self._nav().getCurrentService()
			info = serviciu and serviciu.frontendInfo()
			if not info:
				return -1, None
			slot = (info.getFrontendData() or {}).get("tuner_number", -1)
			return slot, bool(T._stareServiciu(info).get("tuner_locked"))
		except Exception:
			return -1, None

	def nivelZero(self):
		"""True when the current program's tuner sees no carrier (level and quality 0, unlocked): satellite does
		not reach the receiver at all (cable, LNB without power, tuner input), so no other variant on it can
		work; None when it cannot be read"""
		try:
			from Components import HdsMotorTuner as T
			serviciu = self._nav().getCurrentService()
			info = serviciu and serviciu.frontendInfo()
			if not info:
				return None
			st = T._stareServiciu(info)
			nivel, calitate = st.get("tuner_signal_power"), st.get("tuner_signal_quality")
			if nivel is None or calitate is None:
				return None
			return int(nivel) == 0 and int(calitate) == 0 and not st.get("tuner_locked")
		except Exception:
			return None

	def transponder(self, slot):
		"""current program's transponder (tuning format without motor), read while running"""
		try:
			from Components import HdsMotorTuner as T
			return T.programPeTuner(slot)[0]
		except Exception:
			return None

	def porneste(self, ref_text):
		nav = self._nav()
		if nav is None:
			return
		from enigma import eServiceReference
		try:
			nav.playService(eServiceReference(ref_text), checkParentalControl=False)
		except TypeError:
			nav.playService(eServiceReference(ref_text))

	def opreste(self):
		nav = self._nav()
		if nav is not None:
			nav.stopService()

	def refObiect(self, ref_text):
		from enigma import eServiceReference
		return eServiceReference(ref_text)

	def setari(self):
		from Components import HdsSalvareLista as S
		rez = S.setariMemorie()
		c = sys.modules.get("Components.config")
		el = getattr(c.config.usage, "hds_dvbi_rezerva", None) if c is not None else None
		if el is not None:
			rez["rezerva"] = "da" if el.value else "nu"
		return rez

	def legatura(self, ref):
		from Components import HdsDvbIDate as D
		return D.legaturaRef(ref)

	def canalDvbI(self, ref):
		from Components import HdsDvbIDate as D
		return D.canalUrl(D.urlDinRef(ref))

	def stareUrl(self, url):
		from Components import HdsDvbIDate as D
		return D.stareUrl(url)

	def readucere(self):
		"""antenna return state (Components/HdsMotorPozitie.stareReaducere), without loading the module"""
		m = sys.modules.get("Components.HdsMotorPozitie")
		try:
			return m.stareReaducere() if m is not None else {"activa": False}
		except Exception:
			return {"activa": False}

	def motorMerge(self, slot):
		try:
			from Components import HdsMotorTuner as T
			sec = T.controlSec()
			return sec is not None and int(sec.hdsRotorMovingSlot()) == slot
		except Exception:
			return False

	def rotire(self, slot):
		"""what the `slot` tuner motor does according to the kernel (lib/dvb/sec.cpp): ("running", None) while the motor is
		in motion; ("announced", (de_la, at, command)) when the command is noted (hdsNoteRotorMovement), but the motor has not
		yet started (movement clock starts at SET_ROTOR_MOVING, after signal test); ("", None) otherwise, on a tuner without a motor
		and on an image without kernel functions"""
		try:
			from Components import HdsMotorTuner as T
			sec = T.controlSec()
			if sec is None:
				return "", None
			misca = int(sec.hdsRotorMovingSlot()) == slot
			if not sec.hdsRotorInfoValid(slot):
				return ("merge", None) if misca else ("", None)
			trecut = int(sec.hdsRotorElapsedMs(slot))
			oprit = int(sec.hdsRotorStoppedMs(slot))
			if misca or (trecut >= 0 and oprit < 0):
				return "merge", None
			if trecut < 0 and oprit < 0:
				return "anuntata", (int(sec.hdsRotorFromOrbital(slot)), int(sec.hdsRotorToOrbital(slot)),
					int(sec.hdsRotorCmd(slot)))
		except Exception:
			pass
		return "", None

	def standby(self):
		try:
			from Screens import Standby
			return Standby.inStandby is not None
		except Exception:
			return False

	def internetMerge(self):
		try:
			from Components import HdsStareRetea
			return HdsStareRetea.internet()
		except Exception:
			return None

	def anunta(self, text):
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text, MessageBox.TYPE_INFO, 6, "HdsDvbIRezerva")
		except Exception as e:
			print("[HdsDvbIRezerva] mesajul: %r" % (e,))

	def mesajOprit(self, titlu, text, cu_vpn, la_inchidere):
		if self.sesiune is None:
			return
		try:
			from Screens.HdsDvbI import HdsDvbIOprit
			from Tools import Notifications

			# InfoBar may deliver the dialog after a zap. Never retry on the new service.
			ref = self.refCurent()

			def inchis(*rezultat):
				if self.refCurent() == ref:
					la_inchidere(*rezultat)

			Notifications.AddNotificationWithCallback(inchis, HdsDvbIOprit, text, titlu, cu_vpn)
		except Exception as e:
			print("[HdsDvbIRezerva] ecranul canalului oprit: %r" % (e,))

	def vpnNumaiNavigator(self):
		try:
			from Components import HdsVpn
			s = HdsVpn.stare()
			return s.get("legatura") == "conectat" and s.get("mod") == "navigator"
		except Exception:
			return False

	def verdict(self):
		"""(tracked, verdict) of the black screen for the current program (Components/HdsEcranNegru, _STARE set by the
		bar tracker); tracked False when the tracker is missing (different skin, missing module)"""
		m = sys.modules.get("Components.HdsEcranNegru")
		try:
			st = getattr(m, "_STARE", None) if m is not None else None
			if not st or st.get("legatura") is None:
				return False, None
			return True, st.get("verdict")
		except Exception:
			return False, None

	def variante(self, ref):
		"""other channel variants on the same satellite, in list order: [(reference, transponder)]"""
		try:
			from Components import HdsVarianteCanal as V
			return [(v.ref, v.tpk) for v in V.alternative(ref)]
		except Exception as e:
			print("[HdsDvbIRezerva] variantele: %r" % (e,))
			return []

	def varianteCriptate(self, ref):
		"""keys (key()) of the channel `ref`'s encrypted variants, per lamedb (HdsVarianteCanal: CAID written)"""
		try:
			from Components import HdsVarianteCanal as V
			return set(cheie(v.ref) for v in V.alternative(ref) if v.criptat)
		except Exception as e:
			print("[HdsDvbIRezerva] variantele criptate: %r" % (e,))
			return set()

	def polarizari(self, ref):
		"""{key(): "H" or "V"} for all variants of channel `ref` (and itself), per transponder in lamedb
		("11538 H"; circular L as H and R as V, per LNB voltage); "" when unknown (cable, terrestrial)"""
		try:
			from Components import HdsVarianteCanal as V
			rez = {}
			for v in V.toate(ref):
				p = (v.tp or "").split()
				rez[cheie(v.ref)] = TENSIUNE_POLARIZARE.get(p[-1].upper(), "") if len(p) == 2 else ""
			return rez
		except Exception as e:
			print("[HdsDvbIRezerva] polarizarile: %r" % (e,))
			return {}

	def faraModul(self):
		"""True when nothing on the receiver can decrypt: no CI module in slot, no access module running (from module
		list or started by another program, Components/HdsModuleAcces) and none selected that is still starting (first
		MODUL_PORNIRE_S seconds); None when it cannot be read. The answer is kept for MODUL_TINUT_S seconds."""
		acum = time.monotonic()
		t = self._modul["t"]
		if t is not None and 0 <= acum - t < MODUL_TINUT_S:
			return self._modul["rez"]
		rez = None
		try:
			from Components import HdsModuleAcces as M
			rez = True
			if M.sloturi_ci():
				rez = False
			else:
				stari = M.feluri_de_aratat()
				for st in stari:
					if any(e.pids for e in st.emulatoare):
						rez = False
					elif any(e.ales for e in st.emulatoare) and acum - self._inceput < MODUL_PORNIRE_S:
						# only a script that exists and is the selected one (link to a deleted script, remaining
						# after a restore, starts nothing)
						rez = False
				if rez and M.pornite_de_alt_program(stari=stari):
					rez = False
		except Exception as e:
			print("[HdsDvbIRezerva] modulele de acces: %r" % (e,))
			rez = None
		self._modul.update(t=acum, rez=rez)
		return rez

	def mesajDinNou(self):
		"""black screen message is decided again (no more variants pending)"""
		m = sys.modules.get("Components.HdsEcranNegru")
		try:
			leg = m._STARE.get("legatura") if m is not None else None
			if leg is not None:
				leg.dinNou()
		except Exception as e:
			print("[HdsDvbIRezerva] mesajul ecranului negru: %r" % (e,))

	def noteazaVarianta(self, ref, merge):
		try:
			from Components import HdsVarianteCanal as V
			V.noteaza(ref, merge)
		except Exception as e:
			print("[HdsDvbIRezerva] nota variantei: %r" % (e,))

	def taraCanalului(self, canal):
		try:
			from Components import HdsDvbISetari as S
			tara = S.citeste().get("tara", "")
			return S.numeTara(tara) if tara else _t(T_TARA_LISTEI)
		except Exception:
			return _t(T_TARA_LISTEI)

	def incearcaInFundal(self, url, la_gata):
		"""in-house attempt of an address on a thread; la_gata(status, code) on thread enigma2"""
		def fir():
			try:
				from Components import HdsDvbIIncercare as I
				from Components import HdsDvbIDate as D
				st, cod = I.incearca(url)
				D.noteazaIncercari({url: (st, cod)})
			except Exception as e:
				print("[HdsDvbIRezerva] incercarea %s: %r" % (url, e))
				return
			try:
				from twisted.internet import reactor
				reactor.callFromThread(la_gata, st, cod)
			except Exception:
				pass
		threading.Thread(target=fir, name="HdsDvbI-incercare-canal", daemon=True).start()

	def proba(self, slot, tp, la_gata):
		"""channel transponder tried on the free tuner, without motor command; la_gata(True / False) on thread enigma2. Does not
		stop anything: if the tuner cannot be taken without stopping the program, the response is False."""
		p = Proba(slot, tp, la_gata)
		p.porneste()
		return p


class Proba(object):
	"""An attempt of the satellite channel transponder on the free tuner (LuareTuner + acordFaraMotor + readings)."""

	def __init__(self, slot, tp, la_gata):
		self.slot, self.tp, self.la_gata = slot, tp, la_gata
		self.ceas = None
		self.citiri = 0
		self.prinderi = 0
		self.gata = False

	def porneste(self):
		# direct allocation, without LuareTuner: with internet on TV the tuner is free; if not (a recording, an
		# extension), nothing is stopped and the attempt is considered as no signal
		try:
			from enigma import eDVBResourceManager
			canal = eDVBResourceManager.getInstance().allocateRawChannel(self.slot)
			fe = canal.getFrontend() if canal is not None else None
		except Exception:
			canal, fe = None, None
		if fe is None:
			self._termina(False)
			return
		self.canal, self.fe = canal, fe
		from Components import HdsMotorTuner as T
		if T.acordFaraMotor(fe, self.tp) != 0:
			self._termina(False)
			return
		from enigma import eTimer
		self.ceas = eTimer()
		self.ceas.callback.append(self._citeste)
		self.ceas.start(500, False)

	def _citeste(self):
		self.citiri += 1
		try:
			d = {}
			self.fe.getFrontendStatus(d)
			blocat = bool(d.get("tuner_locked")) and str(d.get("tuner_state", "")) != "TUNING"
		except Exception:
			blocat = False
		self.prinderi = self.prinderi + 1 if blocat else 0
		if self.prinderi >= PRINDERI:
			self._termina(True)
		elif self.citiri * 0.5 >= ASTEPTARE_PROBA_S:
			self._termina(False)

	def anuleaza(self):
		"""Stops the clock and leaves the tuner without calling the result."""
		if self.gata:
			return
		self.gata = True
		if self.ceas is not None:
			self.ceas.stop()
		# raw channel is left: frontend closes itself (lib/dvb/dvb.h, dec_use)
		self.canal = self.fe = None

	def _termina(self, prins):
		if self.gata:
			return
		self.anuleaza()
		try:
			self.la_gata(prins)
		except Exception as e:
			print("[HdsDvbIRezerva] dupa proba: %r" % (e,))


# ------------------------------------------------------------------ logica
class Paznic(object):
	def __init__(self, mediu):
		self.m = mediu
		self.activa = None        # internet transition in progress (dict) or None
		self.fara_de = None       # since when the current satellite program has been without signal
		self.urmarit = ""         # monitored satellite program
		self.fara_trecere = ""    # program on which we do not switch to internet until the next zap (variant stopped)
		self.dvbi_vazut = ""      # last DVB-I channel started (for the message and attempt at startup)
		self.mesaje = {}          # url -> time of last message
		self.jurnal = []          # what was done (for tests and for /api)
		self.anuntata = None      # ((slot, de_la, at, command), first sight) of the noted and unstarted motor command
		self.astept_rotirea = False   # logged that the transition is waiting for antenna stop
		self._setari = (0, None)
		# variants (HdsVarianteCanal): the string of attempts from the user's zap: {"start", "tried" (keys),
		# "started" (program started here), "pornit_la", "noted"}; program without variants until next zap; seen verdict
		# (ref, code, since when); variant chosen by user at MENU, to be kept after its zap
		self.lant = None
		self.fara_variante = ""
		self.nu_merge = None
		self.ales_de_om = ""
		self.manuala = ""
		self.pierderi = {}  # Transponder -> (expiry on the monotonic clock, repeated loss).
		self.generatie = self._generatieZap()

	def _generatieZap(self):
		f = getattr(self.m, "generatieZap", None)
		return f() if f is not None else None

	def _porneste(self, ref):
		# Our zap belongs to the attempt; any other request invalidates it.
		self.m.porneste(ref)
		self.generatie = self._generatieZap()

	def _permisa(self):
		return not self.m.standby() and getattr(self.m, "schimbarePermisa", lambda: True)()

	def _variantePornite(self):
		return getattr(self.m, "varianteSingure", lambda: False)()

	def _uitaVariantele(self):
		self.lant = None
		self.nu_merge = None
		self.fara_variante = self.manuala

	def _suspendaProba(self):
		# Keeps DVB origin, but invalidates any already scheduled result.
		a = self.activa
		if a is not None:
			a["bilet_proba"] = object()
			proba = a.pop("sarcina_proba", None)
			if proba is not None:
				proba.anuleaza()
			a["proba"] = False

	def _uitaIncercarea(self):
		"""Cancels without zap back and without writing user settings."""
		a = self.activa
		self.activa = None
		proba = a.get("sarcina_proba") if a is not None else None
		if proba is not None:
			proba.anuleaza()
		self._uitaVariantele()
		self.fara_de = None
		self.fara_trecere = ""
		self.astept_rotirea = False
		self.anuntata = None

	def _noteaza(self, text):
		print("[HdsDvbIRezerva] %s" % text)
		self.jurnal.append(text)
		del self.jurnal[:-50]

	def setari(self):
		"""settings, read again at most once every 10 s"""
		acum = self.m.acum()
		if self._setari[1] is None or acum - self._setari[0] > 10:
			try:
				self._setari = (acum, self.m.setari())
			except Exception:
				self._setari = (acum, {})
		return self._setari[1] or {}

	def pornita(self):
		s = self.setari()
		return str(s.get("activ", "da")).lower() in ("da", "yes", "1", "true") and \
			str(s.get("rezerva", "da")).lower() in ("da", "yes", "1", "true")

	# ---- what prompts the antenna return (Components/HdsMotorPozitie.py)
	def programInlocuit(self, slot):
		a = self.activa
		if a is None or a["slot"] != slot or not acelasi(self.m.refCurent(), a["internet"]):
			return None
		return a["orbital"]

	def refSatelit(self):
		a = self.activa
		if a is not None and acelasi(self.m.refCurent(), a["internet"]):
			return a["sat"]
		return None

	def esteRefRezerva(self, ref):
		a = self.activa
		return a is not None and acelasi(ref, a["internet"])

	def probaInCurs(self, slot):
		"""True while the channel transponder attempt holds the `slot` tuner (raw channel, until ASTEPTARE_PROBA_S):
		return waits, so LuareTuner does not stop internet image to take the tuner"""
		a = self.activa
		return a is not None and a["slot"] == slot and bool(a["proba"])

	def predaSatelitului(self, slot, luare=None):
		"""return caught no reference and rotates the antenna: internet stops, and the verification tuner puts back
		the satellite program (as after a verification that stopped it). -> True if a transition was here"""
		a = self.activa
		if a is None or a["slot"] != slot:
			return False
		self.activa = None
		self.fara_de = None
		self._noteaza("readucerea roteste antena: inapoi pe satelit (%s)" % a["nume"])
		if acelasi(self.m.refCurent(), a["internet"]):
			self.m.opreste()
		if luare is not None:
			try:
				luare.oldref = self.m.refObiect(a["sat"])
				luare.am_oprit_canalul = True
			except Exception as e:
				print("[HdsDvbIRezerva] programul de satelit pentru readucere: %r" % (e,))
		return True

	# ---- the beat
	def bate(self):
		acum = self.m.acum()
		ref = self.m.refCurent()
		generatie = self._generatieZap()
		if generatie != self.generatie:
			self.generatie = generatie
			self.manuala = ""
			self._uitaIncercarea()
			self.urmarit = ""
		if self.ales_de_om and acelasi(ref, self.ales_de_om):
			self.manuala = self.fara_variante = ref
			self.ales_de_om = ""
		flux = ref.startswith(("4097:", "5002:"))
		if not flux:
			self.dvbi_vazut = ""
		pornite = self._variantePornite()
		if not pornite:
			self._uitaVariantele()
		if (pornite or self.pornita()) and not self._permisa():
			if self.activa is not None and acelasi(ref, self.activa["internet"]):
				self._suspendaProba()
				self._uitaVariantele()
				return
		if not (pornite or self.pornita()) or not self._permisa():
			if self.activa is not None:
				self.dvbi_vazut = ref
			self._uitaIncercarea()
			self.urmarit = ref
			# A manually chosen DVB-I channel keeps the country-blocked message.
			if flux and not self.m.standby():
				self._canalDvbI(acum, ref)
			return
		if self.activa is not None:
			self._bateInternet(acum, ref)
			return
		if ref != self.urmarit:
			self.urmarit = ref
			self.fara_de = None
			self.fara_trecere = ""
			self.astept_rotirea = False
			self._varianteLaZap(ref, acum)
		if not ref:
			return
		if pornite and canalDvb(ref):
			# A lock on any service, including a manual choice, clears the carrier's history.
			if self.pierderi:
				tp = transponderRef(ref)
				if tp in self.pierderi and (self.pierderi[tp][0] <= acum or self.m.semnal()[1]):
					del self.pierderi[tp]
			if not acelasi(ref, self.fara_variante) and self._bateVariante(acum, ref):
				# Wait for the next DVB alternative before trying the internet.
				self.fara_de = None
				return
		if ref == self.fara_trecere:
			return
		if flux:
			self._canalDvbI(acum, ref)
			return
		self.dvbi_vazut = ""
		if not canalDvb(ref):
			return
		if not self.pornita():
			self.fara_de = None
			return
		leg = self.m.legatura(ref)
		if leg is None or self.m.standby():
			self.fara_de = None
			return
		slot, blocat = self.m.semnal()
		if blocat is None or slot < 0:
			return
		# read and with signal: first sight of a noted and unstarted command is remembered as early as possible
		rotire = self._rotireInCurs(slot, acum)
		if not rotire:
			self.astept_rotirea = False
		if blocat:
			self.fara_de = None
			return
		r = self.m.readucere()
		if r.get("activa") and r.get("slot") == slot and r.get("in_curs"):
			# a rotation (or bypass) is in progress: satellite program remains the return's
			self.fara_de = None
			return
		if rotire:
			# antenna is on the way: countdown starts again after motor stop
			if not self.astept_rotirea:
				self.astept_rotirea = True
				self._noteaza("fara semnal pe %s cat antena se roteste: trecerea pe internet asteapta oprirea motorului"
					% leg["nume"])
			self.fara_de = None
			return
		if self.fara_de is None:
			self.fara_de = acum
			return
		if acum - self.fara_de < PRAG_S:
			return
		st, cod, _ora = self.m.stareUrl(leg["url"])
		if st in STARI_FARA_TRECERE:
			self.fara_de = None
			self.fara_trecere = ref   # on this program no more attempts until next zap
			if st == "oprit_tara":
				self._mesajOprit(acum, leg["url"], leg["nume"], cod, rezerva=True)
			return
		if self.m.internetMerge() is False:
			return
		tp = self.m.transponder(slot)
		internet = leg["ref"] + ":" + leg["nume"].replace(":", " ")
		self.activa = {"sat": ref, "internet": internet, "slot": slot, "orbital": self._orbital(ref, tp),
			"url": leg["url"], "nume": leg["nume"], "tp": tp, "pornita_la": acum, "pas": 0,
			"urmatoarea": acum + PASI_S[0], "proba": False, "prinse": 0}
		self.fara_de = None
		self._noteaza("fara semnal pe %s de %d s: trece pe internet (%s)" % (leg["nume"], PRAG_S, leg["url"]))
		self._porneste(internet)
		self.m.anunta(_t(T_PE_INTERNET) % leg["nume"])

	# ---- variants of the same channel on the same satellite
	def _varianteLaZap(self, ref, acum):
		l = self.lant
		if l is not None and l["pornit"] and acelasi(ref, l["pornit"]):
			l["pornit_la"] = acum   # program started here by reserve
			return
		# user zap (or other program): attempt sequence ends
		self.lant = None
		self.nu_merge = None
		if self.ales_de_om and acelasi(ref, self.ales_de_om):
			self.manuala = ref
		elif not acelasi(ref, self.manuala):
			self.manuala = ""
		self.fara_variante = self.manuala
		self.ales_de_om = ""

	def alesDeOm(self, ref):
		"""variant chosen by user in MENU ("Other variants"): not replaced until next zap"""
		self.ales_de_om = ref
		if acelasi(self.m.refCurent(), ref):
			self.manuala = ref
			self.urmarit = self.m.refCurent()
			self.fara_de = None
			self.fara_trecere = ""
			self.astept_rotirea = False
			self.lant = None
			self.nu_merge = None
			self.fara_variante = ref

	def _pierdereSemnal(self, tp, acum):
		# Pop and reinsert to evict the least recent failure first.
		expira, _ = self.pierderi.pop(tp, (acum, False))
		self.pierderi[tp] = (acum + ISTORIC_SEMNAL_S, expira > acum)
		if len(self.pierderi) > MAX_TP_FARA_SEMNAL:
			del self.pierderi[next(iter(self.pierderi))]

	def _candidati(self, ref, cod=None):
		"""Keep eligible alternatives in list order within each signal priority."""
		if not hasattr(self.m, "variante"):
			return []   # an environment without variants (other tests, other modules): as before
		if cod == "fara_semnal" and self._faraPurtatoare():
			# tuner at 0% (no carrier): variants are all on the same satellite, so none can work; user no
			# longer waits ~40 s at each zap (support 921501), and internet transition comes after PRAG_S
			return []
		l = self.lant
		incercate = l["incercate"] if l is not None else ()
		tp = transponderRef(ref) if cod in CODURI_TRANSPONDER else ""
		rez = [(r, tpv) for r, tpv in self.m.variante(ref) if cheie(r) not in incercate and not (tp and tpv == tp)]
		morti = self._morti(ref, cod) if rez else {}
		if morti:
			# DVR: dead satellite transponders (and their polarization) cut variants that cannot work
			pol = self._polarizari(ref) if len(morti) >= MORTI_SATELIT else {}
			rez = [x for x in rez if not self._peMort(x, morti, pol)]
		if rez and cod == "criptat" and self._faraModul():
			# DVJ: nothing decrypts, so no encrypted variant can provide image; remaining are unencrypted ones
			criptate = self._criptate(ref)
			rez = [x for x in rez if cheie(x[0]) not in criptate]
		if len(rez) > 1 and self.pierderi:
			# A repeated loss lowers priority only. A last resort can still recover.
			acum = self.m.acum()
			def laCoada(varianta):
				expira, repetat = self.pierderi.get(varianta[1], (0, False))
				return repetat and expira > acum
			rez.sort(key=laCoada)
		return rez

	def _morti(self, ref, cod):
		"""{transponder: polarization} of transponders that failed with fara_semnal in the current string, plus that of `ref` when
		its verdict is fara_semnal (not yet entered in the string)"""
		l = self.lant
		morti = dict(l.get("morti") or {}) if l is not None else {}
		if cod == "fara_semnal":
			tp = transponderRef(ref)
			if tp and tp not in morti:
				morti[tp] = self._polarizare(ref)
		return morti

	def _polarizari(self, ref):
		"""Mediu.polarizari; {} when environment doesn't know (other tests, other modules)"""
		f = getattr(self.m, "polarizari", None)
		try:
			return dict(f(ref) or {}) if f is not None else {}
		except Exception:
			return {}

	def _polarizare(self, ref):
		return self._polarizari(ref).get(cheie(ref), "")

	def _peMort(self, varianta, morti, pol):
		"""True when variant (reference, transponder) cannot work: its transponder is dead, or satellite has
		MORTI_SATELIT dead transponders and its polarization is dead (H dead and V alive: variants on V remain)"""
		r, tpv = varianta
		if tpv and tpv in morti:
			return True
		if len(morti) < MORTI_SATELIT:
			return False
		moarte = set(p for p in morti.values() if p)
		if len(moarte) != 1:
			return True   # both polarizations dead or none known: satellite is not received
		p = pol.get(cheie(r), "")
		return not p or p in moarte

	def _faraModul(self):
		"""nothing decrypts (Mediu.faraModul); False when environment doesn't know or cannot be read (as before)"""
		f = getattr(self.m, "faraModul", None)
		try:
			return f is not None and f() is True
		except Exception:
			return False

	def _criptate(self, ref):
		f = getattr(self.m, "varianteCriptate", None)
		try:
			return set(f(ref)) if f is not None else set()
		except Exception:
			return set()

	def _faraPurtatoare(self):
		"""current program's tuner at 0% (Mediu.nivelZero); False when environment doesn't know or cannot be read"""
		f = getattr(self.m, "nivelZero", None)
		try:
			return bool(f is not None and f())
		except Exception:
			return False

	def variantaUrmeaza(self, ref, cod=None):
		"""True when program `ref` still has a variant to attempt (black screen message waits)"""
		if not canalDvb(ref) or acelasi(ref, self.fara_variante) or self.activa is not None:
			return False
		if not self._variantePornite() or not self._permisa():
			return False
		if self.generatie != self._generatieZap() or not acelasi(ref, self.m.refCurent()):
			return False
		return bool(self._candidati(ref, cod))

	def inlocuitDe(self, ref):
		"""program started here instead of channel `ref` (working variant), or None"""
		if not self._variantePornite() or self.generatie != self._generatieZap():
			return None
		l = self.lant
		if l is None or not l["pornit"] or not acelasi(ref, l["inceput"]) or acelasi(ref, l["pornit"]):
			return None
		acum = self.m.refCurent()
		return acum if acelasi(acum, l["pornit"]) else None

	def _codNuMerge(self, acum, ref):
		"""(code, tracked): why program `ref` doesn't work now (black screen verdict), or (None, tracked)"""
		urmarit, v = self.m.verdict()
		radio = False
		try:
			radio = int(ref.split(":")[2], 16) in TIPURI_RADIO
		except (IndexError, ValueError):
			pass
		if urmarit and not radio:
			if v is not None and acelasi(v.get("ref"), ref) and v.get("cod") in CODURI_VARIANTA:
				return v.get("cod"), True
			return None, True
		# radio (no verdict) and a bar without tracker: only signal loss
		slot, blocat = self.m.semnal()
		if slot >= 0 and blocat is False:
			return "fara_semnal", False
		return None, False

	def _bateVariante(self, acum, ref):
		"""-> True when heartbeat is the variants' (one pending or just started)"""
		if not hasattr(self.m, "variante") or self.m.standby():
			self.nu_merge = None
			return False
		cod, urmarit = self._codNuMerge(acum, ref)
		l = self.lant
		if cod is None:
			self.nu_merge = None
			if urmarit and l is not None and l["pornit"] and acelasi(ref, l["pornit"]) and not l["notat"] and \
					acum - l["pornit_la"] >= PRAG_MERGE_S:
				# variant started here provides image: list shows it from now on
				l["notat"] = True
				self._noteaza("varianta merge: %s" % ref)
				self.m.noteazaVarianta(ref, True)
			return False
		slot = self.m.semnal()[0]
		if slot >= 0:
			r = self.m.readucere()
			if r.get("activa") and r.get("slot") == slot and r.get("in_curs"):
				self.nu_merge = None
				return False
			if self._rotireInCurs(slot, acum):
				self.nu_merge = None
				return False
		alt = self._candidati(ref, cod)
		if not alt and cod == "fara_semnal" and getattr(self, "nota_purtatoare", "") != ref and self._faraPurtatoare():
			self.nota_purtatoare = ref
			self._noteaza("fara purtatoare pe tuner (nivel 0%%) pentru %s: variantele de pe acelasi satelit nu se incearca"
				% ref)
		if not alt and cod == "criptat" and l is None and getattr(self, "nota_modul", "") != ref and \
				self.m.variante(ref) and self._faraModul():
			self.nota_modul = ref
			self._noteaza("%s criptat si niciun modul de acces nu decripteaza: variantele criptate nu se incearca" % ref)
		if not alt and l is None:
			return False
		if self.nu_merge is None or not acelasi(self.nu_merge[0], ref) or self.nu_merge[1] != cod:
			self.nu_merge = (ref, cod, acum)
		if acum - self.nu_merge[2] < (PRAG_VARIANTA_S if urmarit else PRAG_S):
			return bool(alt)
		if l is None:
			l = self.lant = {"inceput": ref, "incercate": set(), "pornit": "", "pornit_la": acum, "notat": False,
				"morti": {}}
		l["incercate"].add(cheie(ref))
		if cod == "fara_semnal":
			morti = l.setdefault("morti", {})
			nou = self._morti(ref, cod)
			# Only count a confirmed loss once per tuning chain, never during a preview.
			for tp in nou:
				if tp not in morti:
					self._pierdereSemnal(tp, acum)
			if len(nou) >= MORTI_SATELIT and len(morti) < MORTI_SATELIT and not alt and \
					any(cheie(r) not in l["incercate"] for r, _tp in self.m.variante(ref)):
				self._noteaza("fara semnal pe %d transpondere ale satelitului (%s): celelalte variante nu se mai incearca"
					% (len(nou), ", ".join(sorted(set(p or "?" for p in nou.values())))))
			morti.update(nou)
		self.nu_merge = None
		self.m.noteazaVarianta(ref, False)
		urm = alt[0][0] if alt else None
		if urm is None:
			self.fara_variante = l["inceput"]
			if acelasi(ref, l["inceput"]):
				self._noteaza("nicio varianta nu merge pentru %s (%s)" % (ref, cod))
				# black screen message, hidden while a variant was pending, is decided again
				self.m.mesajDinNou()
				return False
			self._noteaza("nicio varianta nu merge (%s): inapoi pe %s" % (cod, l["inceput"]))
			l["pornit"], l["pornit_la"], l["notat"] = l["inceput"], acum, True
			self._porneste(l["inceput"])
			return True
		self._noteaza("%s nu merge (%s): trece pe varianta %s" % (ref, cod, urm))
		# Even a refused playService is an attempt; do not repeat target infinitely.
		l["incercate"].add(cheie(urm))
		l["pornit"], l["pornit_la"], l["notat"] = urm, acum, False
		self._porneste(urm)
		return True

	def _rotireInCurs(self, slot, acum):
		"""True while `slot` tuner antenna is on the way: motor running, or command noted and motor not yet started at
		most ROTIRE_ANUNTATA_S from first sight of same command (state remaining from a caught test does not stop transition,
		not even after a zap on the same satellite, which sends no new command)"""
		stare, comanda = self.m.rotire(slot)
		if stare == "merge":
			self.anuntata = None
			return True
		if stare != "anuntata":
			self.anuntata = None
			return False
		cheie = (slot,) + tuple(comanda)
		if self.anuntata is None or self.anuntata[0] != cheie:
			self.anuntata = (cheie, acum)
		return acum - self.anuntata[1] < ROTIRE_ANUNTATA_S

	def _orbital(self, ref, tp):
		if tp and tp.get("orbital_position") is not None:
			try:
				return int(tp["orbital_position"])
			except (TypeError, ValueError):
				pass
		try:
			ns = int(ref.split(":")[6], 16)
			return (ns >> 16) & 0xFFFF
		except (IndexError, ValueError):
			return -1

	def _bateInternet(self, acum, ref):
		a = self.activa
		if not acelasi(ref, a["internet"]):
			# user zap, standby, or return started something else: nothing to put back
			self.activa = None
			self.urmarit = ref
			self.fara_de = None
			self._noteaza("trecerea pe internet s-a terminat: alt program (%s)" % (ref or "nimic"))
			return
		if not self.pornita():
			self._inapoi("setarea oprita")
			return
		if a["proba"] or acum < a["urmatoarea"] or a["tp"] is None:
			return
		r = self.m.readucere()
		if r.get("activa") and r.get("slot") == a["slot"] and (r.get("verificare") or r.get("ocolire") or r.get("in_curs")):
			return   # tuner is the return's now
		if self.m.motorMerge(a["slot"]):
			return
		a["proba"] = True
		bilet = a["bilet_proba"] = object()
		a["sarcina_proba"] = self.m.proba(a["slot"], a["tp"], lambda prins: self._dupaProba(prins, a, bilet))

	def _dupaProba(self, prins, incercare=None, bilet=None):
		a = self.activa
		if a is None or (incercare is not None and a is not incercare):
			return
		if bilet is not None and a.get("bilet_proba") is not bilet:
			return
		if not self.pornita() or self.generatie != self._generatieZap():
			self._uitaIncercarea()
			return
		if not self._permisa():
			self._suspendaProba()
			return
		a["proba"] = False
		acum = self.m.acum()
		if prins:
			self._inapoi("transponderul canalului se receptioneaza")
			return
		a["pas"] = min(a["pas"] + 1, len(PASI_S) - 1)
		a["urmatoarea"] = acum + PASI_S[a["pas"]]

	def _inapoi(self, motiv):
		a = self.activa
		self.activa = None
		self.fara_de = None
		self.urmarit = a["sat"]
		self._noteaza("inapoi pe satelit (%s): %s" % (a["nume"], motiv))
		if acelasi(self.m.refCurent(), a["internet"]):
			self._porneste(a["sat"])
			self.m.anunta(_t(T_INAPOI) % a["nume"])

	# ---- DVB-I channels started (message for those stopped by country)
	def _canalDvbI(self, acum, ref):
		if ref == self.dvbi_vazut:
			return
		self.dvbi_vazut = ref
		c = self.m.canalDvbI(ref)
		if c is None:
			return
		url = c["url"]
		st, cod, ora = self.m.stareUrl(url)
		if st == "oprit_tara":
			self._mesajOprit(acum, url, c["nume"], cod)
		elif st == "adresa_moarta":
			self._mesajMoarta(acum, url, c["nume"], cod)
		if not st or time.time() - ora > REINCERCARE_S:
			self.m.incearcaInFundal(url, lambda s, k, r=ref, u=url, n=c["nume"]: self._dupaIncercare(r, u, n, s, k))

	def _dupaIncercare(self, ref, url, nume, st, cod):
		if self.m.refCurent() != ref:
			return
		if st == "oprit_tara":
			self._mesajOprit(self.m.acum(), url, nume, cod)
		elif st == "adresa_moarta":
			self._mesajMoarta(self.m.acum(), url, nume, cod)

	def _poateMesaj(self, acum, url):
		ultima = self.mesaje.get(url)
		if ultima is not None and acum - ultima < MESAJ_PAUZA_S:
			return False
		self.mesaje[url] = acum
		return True

	def _mesajOprit(self, acum, url, nume, cod, rezerva=False):
		if not self._poateMesaj(acum, url):
			return
		# AS344: VPN screen shows the refused channel and the path it was attempted on (via VPN, with exit country, or direct)
		try:
			from Components import HdsVpn
			HdsVpn.noteazaRefuz(nume, url, cod)
		except Exception as e:
			print("[HdsDvbIRezerva] VPN, canalul refuzat: %r" % (e,))
		if int(cod or 403) in (401, 403):
			self._noteaza("acces DVB-I refuzat: HTTP %d" % int(cod or 403))
			text = _t(T_REFUZ_TEXT) % (nume, int(cod or 403))
			if self.m.vpnNumaiNavigator():
				text += " " + _t(T_VPN_NAVIGATOR)
			self.m.mesajOprit(_t(T_REFUZ), text, True, lambda *r: self._dupaMesaj(url, *r))
			return
		tara = self.m.taraCanalului(url)
		text = (_t(T_OPRIT_REZERVA) if rezerva else _t(T_OPRIT_TEXT)) % (nume, int(cod or 403), tara)
		if self.m.vpnNumaiNavigator():
			text += " " + _t(T_VPN_NAVIGATOR)
		self._noteaza("canal oprit pentru tara: %s (%s)" % (nume, cod))
		self.m.mesajOprit(_t(T_OPRIT), text, True, lambda *r: self._dupaMesaj(url, *r))

	def _mesajMoarta(self, acum, url, nume, cod):
		if not self._poateMesaj(acum, url):
			return
		self.m.mesajOprit(_t(T_MOARTA), _t(T_MOARTA_TEXT) % (nume, int(cod or 404)), False, lambda *r: None)

	def _dupaMesaj(self, url, vpn_deschis=False, *rest):
		"""after VPN setting the channel is attempted again; if it works and is still on screen, it starts again"""
		if not vpn_deschis:
			return
		ref = self.m.refCurent()

		def gata(st, cod, r=ref):
			if st == "merge" and self.m.refCurent() == r and r:
				self.dvbi_vazut = ""
				self.m.porneste(r)
		self.m.incearcaInFundal(url, gata)


# ------------------------------------------------------------------ instance (a session)
_PAZNIC = [None]
_CEAS = [None]
_CEAS_PORNIT = [False]
_DIAGNOSTIC = [None]


def actualizeazaCeas():
	"""No replacement heartbeat when both options are off."""
	p, c = _PAZNIC[0], _CEAS[0]
	if p is None or c is None:
		return
	pornit = p._variantePornite() or p.pornita()
	if pornit and not _CEAS_PORNIT[0]:
		c.start(BATAIE_MS, False)
	elif not pornit and _CEAS_PORNIT[0]:
		c.stop()
	_CEAS_PORNIT[0] = bool(pornit)


def _serviciuSchimbat(eveniment):
	"""Manual DVB-I diagnostic wakes up at zap, without replacement clock."""
	from enigma import iPlayableService
	p = _PAZNIC[0]
	if p is None:
		return
	if eveniment == iPlayableService.evEnd:
		p.dvbi_vazut = ""
	elif eveniment == iPlayableService.evStart and not _CEAS_PORNIT[0]:
		from enigma import eTimer
		if _DIAGNOSTIC[0] is None:
			c = eTimer()
			c.callback.append(_bateSigur)
			_DIAGNOSTIC[0] = c
		_DIAGNOSTIC[0].start(0, True)


def opresteVariantele():
	"""Stopping DVB variants does not stop DVB-I reserve."""
	p = _PAZNIC[0]
	if p is not None:
		p._uitaVariantele()
		p.m.mesajDinNou()


def rezervaSchimbata(pornita):
	"""Cancels only DVB-I test; DVB chain remains independent."""
	p = _PAZNIC[0]
	if p is not None:
		p._setari = (0, None)
		p.fara_de = None
		if not pornita and p.activa is not None:
			a, p.activa = p.activa, None
			proba = a.get("sarcina_proba")
			if proba is not None:
				proba.anuleaza()
		actualizeazaCeas()


def porneste(sesiune):
	"""from DVB-I plugin, at session startup: heartbeat at BATAIE_MS on enigma2 thread"""
	if _PAZNIC[0] is not None:
		return _PAZNIC[0]
	p = Paznic(Mediu(sesiune))
	_PAZNIC[0] = p
	try:
		from enigma import eTimer
		c = eTimer()
		c.callback.append(_bateSigur)
		_CEAS[0] = c
		_CEAS_PORNIT[0] = False
		nav = p.m._nav()
		if nav is not None:
			nav.event.append(_serviciuSchimbat)
		actualizeazaCeas()
	except Exception as e:
		print("[HdsDvbIRezerva] ceasul: %r" % (e,))
	return p


def _bateSigur():
	p = _PAZNIC[0]
	if p is None:
		return
	try:
		p.bate()
	except Exception as e:
		print("[HdsDvbIRezerva] bataia: %r" % (e,))


def programInlocuit(slot):
	"""orbital of the satellite channel now replaced by internet on `slot` tuner, or None (HdsMotorPozitie)"""
	p = _PAZNIC[0]
	return p.programInlocuit(slot) if p is not None else None


def refSatelit():
	p = _PAZNIC[0]
	return p.refSatelit() if p is not None else None


def esteRefRezerva(ref):
	p = _PAZNIC[0]
	return p.esteRefRezerva(ref) if p is not None else False


def predaSatelitului(slot, luare=None):
	p = _PAZNIC[0]
	return p.predaSatelitului(slot, luare) if p is not None else False


def probaInCurs(slot):
	p = _PAZNIC[0]
	return p.probaInCurs(slot) if p is not None else False


def stare():
	"""for web page and tests: transition in progress, without objects"""
	p = _PAZNIC[0]
	if p is None or p.activa is None:
		return {"activa": False}
	a = p.activa
	return {"activa": True, "nume": a["nume"], "url": a["url"], "slot": a["slot"], "orbital": a["orbital"]}


def variantaUrmeaza(ref, cod=None):
	"""black screen message waits: program still has a variant to attempt (Screens/HdsEcranNegru.py)"""
	p = _PAZNIC[0]
	try:
		return p.variantaUrmeaza(ref, cod) if p is not None and cod in CODURI_VARIANTA else False
	except Exception as e:
		print("[HdsDvbIRezerva] varianta urmatoare: %r" % (e,))
		return False


def inlocuitDe(ref):
	"""program started by reserve instead of channel `ref` (a variant of it), or None (Screens/ChannelSelection.zap)"""
	p = _PAZNIC[0]
	try:
		return p.inlocuitDe(ref) if p is not None else None
	except Exception as e:
		print("[HdsDvbIRezerva] inlocuirea: %r" % (e,))
		return None


def alesDeOm(ref):
	"""variant chosen by user in MENU, kept until next zap"""
	p = _PAZNIC[0]
	if p is not None:
		p.alesDeOm(ref)


def refuzLaZap(nume, cod, reia):
	"""Queue the refusal before a player exists, even during a screen transition."""
	from Tools import Notifications
	from Screens.HdsDvbI import HdsDvbIOprit
	Notifications.AddNotificationWithCallback(reia, HdsDvbIOprit,
		_t(T_REFUZ_TEXT) % (nume, cod), _t(T_REFUZ), True)


def arataRefuzAcces(ref, info=None):
	"""Same window for already measured refusal of DVB-I channel, once per channel."""
	p = _PAZNIC[0]
	if p is None or ref is None:
		return False
	text = ref.toString() if hasattr(ref, "toString") else str(ref)
	c = p.m.canalDvbI(text)
	if c is None:
		return False
	stare, cod, _ora = p.m.stareUrl(c["url"])
	if info is not None:
		from Components import HdsDvbIDate as D
		masurat = D.codHttpRefuz(info)
		if masurat:
			if (stare, cod) != ("oprit_tara", masurat):
				D.noteazaIncercari({c["url"]: ("oprit_tara", masurat)})
			stare, cod = "oprit_tara", masurat
	if stare != "oprit_tara" or cod not in (401, 403, 451):
		return False
	p._mesajOprit(p.m.acum(), c["url"], c["nume"], cod)
	return True
