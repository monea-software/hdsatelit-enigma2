# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsImagineDupaPlayer.py (0.7.8): the first channel from the tuner after a player (an internet channel, a movie) comes with
# sound and no picture; the channel restarts itself, once.
#
# What was seen (AX HD51 / Mut@nt HD51 with CI module, support 905152, forum 676): after a stream played by servicemp3
# (GStreamer, dvbvideosink on /dev/dvb/adapter0/video0), the first satellite channel gives sound, the decoder reads
# the picture header (video event, 1920x1080), but shows no frame: the video PTS stays put (hds-zap.log, "video PTS stays
# put"), for minutes, until the next zap, which works. 7 from 7 stream transitions -> TV channel from its logs; even with the
# tuner left open (so not tuning). Commands to the decoder are the same as for a good zap, so the cause is the state left
# by the player in the driver (unproven: see optional DEMUX source patch at decoder opening, as in OE-Alliance).
#
# WHAT IT DOES: after a service that is not DVB (reference type is not 1: 4097 GStreamer, 5001/5002 ServiceApp, any player, and
# movies from disk), on the first TV channel from the tuner (type 1, no path, not radio), when
#   - the video event has arrived (image header read, so decryption works; without event nothing: zaps through the CI module
#     after boot give image at 10-12 s without event, and there is nothing blocked there),
#   - the video PTS (getInfo(sUser + 40), lib/service/servicedvb.cpp) is good and has not moved at all PRAG_BLOCAT_S
#     after the event (good zaps on HD51, and through the CI module: frames at most ~1.1 s after the event),
#   - and the PTS was seen moving after the event on a channel from the tuner in the current interface startup (a board where the
#     PTS never moves starts nothing, only writes the row), the channel starts
# again (Navigation.playService with forceRestart: what the user does with a channel up and back), once per pass. No message on
# screen and no setting: the user sees the channel bar and the picture. Not: radio, timeshift or
# pause, standby, other channel chosen in the meantime; PiP has another decoder and does not pass through here.
#
# IN hds-zap.log (zap component, decoder module):
#   WARN "picture stuck after a player (type 4097): video event at 5,4 s, video PTS stuck 5,0 s (video P, sound
#          S, sound-video D ms); channel restarted, once | channel: ref=..."
#   INFO "after restart: picture came at 4,9 s" or WARN "after restart: still no picture after 20,0 s". Sound PTS
# After a player, the audio PTS is diagnostic only. At H7 startup it also confirms audio progress.
#
# First tuner service after GUI startup: H17 needs a round trip through another channel.
# On H7, restarting the same service worked in both observed stalls. Require advancing
# audio as well as stationary video before rebuilding the decoder on that service.
#
# When switching between two TV channels from the tuner (including DVB-T -> DVB-S2), the header may arrive
# without frames. Only on a board where PTS has already moved: at 6 s from zap we check if it stays in place after
# the event, and HdsEcranNegru confirms free channel and signal. Same single restart, without another timer.
# The upper part (Decision) does not require enigma2: tests on PC, tests/test_ipz_imagine_dupa_player_078.py (tool repository).

import os
import time

PRAG_BLOCAT_S = 5.0           # video PTS still after the video event: image stuck
PRAG_ZAP_S = 6.0              # from the request, as FARA_IMAGINE_MS from hdsjurnalzap
MIN_CITIRI = 3                # good readings after event, all with same PTS, before restart
ASTEAPTA_CITIRI_S = 3.0       # after threshold, how long to wait for missing good readings
ASTEAPTA_EVENIMENT_S = 20.0   # no video event since channel start: no longer tracked
INVATA_FARA_EVENIMENT = 3     # so many consecutive zaps without video event: board does not send it, no longer learned
PAUZA_ZAP_S = 5.0             # boot at first channel: how long to stay on next channel before returning
ZAP_MAX_S = 30.0              # boot at first channel: after this long, do not wait for return to base channel
MODELE_PORNIRE = ("h17", "h7")
LIMITA_H7_S = 25.0
URMARESTE_DUPA_S = 20.0       # after restart: how long to wait for image for log line
PAS_MS = 500                  # PTS reading, only while tracking a channel
MAX_RANDURI_ORA = 20
INFO_PTS_VIDEO = 40           # iServiceInformation.sUser + 40 (servicedvb.cpp)
INFO_PTS_SUNET = 41           # iServiceInformation.sUser + 41 (servicedvb.cpp, from 0.7.8)
TIP_DVB = "1"
STYPE_RADIO = (2, 10)
INFO = "INFO"
AVERT = "AVERT"

ARMAT = "armat"               # after a player: can be restarted
ZAP_DVB = "zap_dvb"           # after another TV channel, only for a free program with signal
INVATA = "invata"             # found only if PTS moves on this receiver
URMARIRE = "urmarire"         # after restart: only log line


def desparteRef(text):
	"""Reference (text) -> (type, stype, path); ("", -1, "") when unreadable."""
	p = (text or "").split(":")
	if len(p) < 10:
		return "", -1, ""
	try:
		stype = int(p[2] or "0", 16)
	except ValueError:
		stype = -1
	return p[0].strip(), stype, (p[10] if len(p) > 10 else "").strip()


def eTvDinTuner(text):
	"""A TV channel from tuner: type 1, no path (no IPTV stream via servicedvb, no recording), not radio."""
	tip, stype, cale = desparteRef(text)
	return tip == TIP_DVB and not cale and stype >= 0 and stype not in STYPE_RADIO


def secunde(s):
	"""2.25 -> "2,2" (comma: four numbers with dot would look like a log filter address)."""
	return ("%.1f" % s).replace(".", ",")


def textPts(video, sunet):
	"""The part with PTSs from the warning line."""
	if sunet is None or sunet <= 0:
		return "video %d, sunet ?" % video
	d = (sunet - video) & 0x7fffffff
	if d >= 0x40000000:
		d -= 0x80000000
	return "video %d, sunet %d, sunet-video %+d ms" % (video, sunet, int(round(d / 90.0)))


class Decizie(object):
	"""Tracking state, nothing from enigma2. clock(): seconds, monotonic."""

	def __init__(self, ceas=None, pornire=False, verifica_strat=False):
		self.ceas = ceas or time.monotonic
		self.pornire = pornire        # startup model, or False on unaffected receivers
		self.tip_dinainte = None      # type of reference started before in main window
		self.ultimul_tv = None
		self.dovedit = False          # video PTS was seen moving after event on a tuner channel
		self.repornit = None          # (reference, time, player type, zap) restarted from here, until its evStart
		self.fara_eveniment = 0       # consecutive zaps tracked without video event
		self.verifica_strat = verifica_strat
		self._gol()

	def _gol(self):
		self.asteapta_video = False
		self.ref = None
		self.stare = None
		self.dupa = None              # previous player type ("boot" = first channel after interface boot)
		self.zap = False              # restart is done with next channel and back (first channel after boot)
		self.t0 = None
		self.t_ev = None
		self.pts = None               # video PTS read after event
		self.citiri = 0               # good readings after event, all with same PTS
		self.t_repornire = None
		self.inceput_blocaj = None
		self.sunet = None
		self.avansuri = 0

	def pornireH7(self):
		return self.pornire == "h7" and self.dupa == "pornire"

	def activ(self):
		return self.stare is not None

	def laStart(self, ref_text):
		"""evStart in main window. -> True when channel is tracked (PTS readings start)."""
		tip = desparteRef(ref_text)[0]
		dinainte, self.tip_dinainte = self.tip_dinainte, tip
		tv, self.ultimul_tv = self.ultimul_tv, ref_text if eTvDinTuner(ref_text) else None
		repornit, self.repornit = self.repornit, None
		self._gol()
		zap = repornit is not None and repornit[3]
		if zap and repornit[0] != ref_text and self.ceas() - repornit[1] < ZAP_MAX_S:
			self.repornit = repornit      # next channel from zapDown: transition, not tracked; return is awaited
			return False
		if not self.ultimul_tv:
			return False
		if repornit is not None and repornit[0] == ref_text and (not zap or self.ceas() - repornit[1] < ZAP_MAX_S):
			self.stare, self.dupa = URMARIRE, repornit[2]
			self.t_repornire = self.ceas() if zap else repornit[1]
		elif dinainte is None and self.pornire:
			self.stare, self.dupa, self.zap = ARMAT, "pornire", self.pornire != "h7"
		elif dinainte and dinainte != TIP_DVB:
			self.stare, self.dupa = ARMAT, dinainte
		elif self.verifica_strat or (not self.dovedit and self.fara_eveniment < INVATA_FARA_EVENIMENT):
			self.stare = INVATA
		elif self.dovedit and tv and tv != ref_text:
			# We do not query the decoder during granting. First video notification starts the clock.
			self.asteapta_video = True
		else:
			return False
		self.ref = ref_text
		self.t0 = self.ceas()
		return self.activ()

	def laEnd(self):
		"""evEnd: channel stopped (zap, standby, exit); a restart requested from here remains until evStart."""
		self._gol()

	def laEveniment(self):
		"""First video event: from now on PTS reads are counted."""
		if self.asteapta_video:
			self.asteapta_video = False
			if self.ceas() - self.t0 >= PRAG_ZAP_S:
				self._gol()
				return
			self.stare = ZAP_DVB
		if self.stare is not None and self.t_ev is None:
			self.fara_eveniment = 0
			self.t_ev = self.ceas()
			self.pts = None
			self.citiri = 0

	def marcheazaRepornirea(self):
		"""Restart requested now: evStart of same reference tracks it (without another restart)."""
		self.repornit = (self.ref, self.ceas(), self.dupa, self.zap)
		self._gol()

	def _pasH7(self, acum, video, sunet):
		"""Require a continuous stall and three forward steps of the 31-bit audio clock."""
		if video is None or video <= 0 or sunet is None or sunet <= 0:
			self.inceput_blocaj = self.sunet = None
			self.avansuri = 0
			return None
		if self.sunet is None:
			self.inceput_blocaj = acum
		elif self.sunet != sunet:
			if ((sunet - self.sunet) & 0x7fffffff) >= 0x40000000:
				self.inceput_blocaj = acum
				self.avansuri = 0
			else:
				self.avansuri += 1
		self.sunet = sunet
		durata = acum - self.inceput_blocaj
		if durata < PRAG_BLOCAT_S or self.avansuri < 3:
			return None
		text = "H7: PTS video pe loc %s s la pornire (%s), sunet in miscare; reiau acelasi canal o data" % (
			secunde(durata), textPts(video, sunet))
		return ("reporneste", (AVERT, text))

	def pas(self, pts, pts_sunet=None, blocat=False):
		"""A read. pts: video PTS (<= 0 or None = unread), pts_sunet same, blocked: standby, timeshift or
		pause. -> None (reads continue) or (action, row): action "ready" (reads stop) or "restart" (channel
		starts again); row = (level, text) to write to log, or None."""
		if self.stare is None:
			return ("gata", None)
		if blocat:
			self._gol()
			return ("gata", None)
		acum = self.ceas()
		stare = self.stare
		h7 = self.pornireH7() and stare == ARMAT
		if h7 and acum - self.t0 >= LIMITA_H7_S:
			self._gol()
			return ("gata", None)
		if self.t_ev is None:
			if h7 or acum - self.t0 < ASTEAPTA_EVENIMENT_S:
				return None
			rand = None
			if stare == URMARIRE:
				rand = (AVERT, "dupa pornirea din nou: fara eveniment video in %s s" % secunde(acum - self.t_repornire))
			self.fara_eveniment += 1
			self._gol()
			return ("gata", rand)
		bun = pts is not None and pts > 0
		if self.verifica_strat and stare == INVATA and (not bun or pts == 0x7fffffff):
			# Wait for two consecutive valid samples within the existing deadline.
			self.pts = None
			bun = False
		if bun and self.pts is not None and pts != self.pts:
			self.dovedit = True
			rand = None
			if stare == URMARIRE:
				rand = (INFO, "dupa pornirea din nou: imaginea a venit la %s s (PTS-ul video se misca)" %
					secunde(acum - self.t_repornire))
			self._gol()
			return ("gata", rand)
		if bun:
			self.pts = pts
			self.citiri += 1
		elif stare == ZAP_DVB:
			self.citiri = 0
		if h7:
			return self._pasH7(acum, pts, pts_sunet)
		blocat_de = acum - self.t_ev
		if stare == ZAP_DVB:
			if acum - self.t0 < PRAG_ZAP_S:
				return None
			# One more step for clock delays, but we do not restart on return from a long stall.
			if self.citiri < MIN_CITIRI or acum - self.t0 > PRAG_ZAP_S + 2 * PAS_MS / 1000.0:
				self._gol()
				return ("gata", None)
			return ("reporneste", (AVERT, "PTS video pe loc dupa %s s de la zap (%s), canal liber cu semnal; "
				"o singura reluare" % (secunde(acum - self.t0), textPts(pts, pts_sunet))))
		if stare == URMARIRE:
			if acum - self.t_repornire < URMARESTE_DUPA_S:
				return None
			rand = (AVERT, "dupa pornirea din nou: tot fara imagine dupa %s s" % secunde(acum - self.t_repornire))
			self._gol()
			return ("gata", rand)
		if blocat_de < PRAG_BLOCAT_S:
			return None
		if self.citiri < MIN_CITIRI:
			if blocat_de < PRAG_BLOCAT_S + ASTEAPTA_CITIRI_S:
				return None
			self._gol()
			return ("gata", None)
		if stare == INVATA:
			self._gol()
			return ("gata", None)
		if self.zap:
			text = ("imaginea sta la primul canal dupa pornirea interfetei: eveniment video la %s s, PTS-ul video pe loc %s s (%s)" %
				(secunde(self.t_ev - self.t0), secunde(blocat_de), textPts(self.pts, pts_sunet)))
			return ("reporneste", (AVERT, text + "; canalul urmator, apoi inapoi, o data"))
		text = "imaginea sta dupa un player (tip %s): eveniment video la %s s, PTS-ul video pe loc %s s (%s)" % (
			self.dupa, secunde(self.t_ev - self.t0), secunde(blocat_de), textPts(self.pts, pts_sunet))
		if not self.dovedit:
			self._gol()
			return ("gata", (AVERT, text + "; nimic pornit: PTS-ul video nu s-a vazut inca miscandu-se pe acest receptor"))
		return ("reporneste", (AVERT, text + "; canalul pornit din nou singur, o data"))


# ------------------------------------------------------------------ link with enigma2 (receiver only)

def _refAcum(nav):
	"""Reference of service started now: first the one given by service (at evStart Navigation hasn't set it yet), then
	Navigation's. -> text or None."""
	try:
		from enigma import iServiceInformation
		service = nav.getCurrentService()
		info = service and service.info()
		text = info and info.getInfoString(iServiceInformation.sServiceref)
		if text:
			return text
	except Exception:
		pass
	try:
		ref = nav.getCurrentlyPlayingServiceReference()
		return ref.toString() if ref is not None else None
	except Exception:
		return None


def _standby():
	try:
		import Screens.Standby
		return Screens.Standby.inStandby is not None or bool(Screens.Standby.inTryQuitMainloop)
	except Exception:
		return False


def _pauza(service):
	"""Timeshift started or pause requested by user on channel bar."""
	try:
		ts = service and service.timeshift()
		if ts and ts.isTimeshiftActive():
			return True
	except Exception:
		pass
	try:
		from Screens.InfoBar import InfoBar
		bara = InfoBar.instance
		return bara is not None and getattr(bara, "seekstate", (0,))[0] == 1
	except Exception:
		return False


def _modelPornire():
	"""Resolve the image machinebuild and the driver name to the same board."""
	try:
		from Tools.HardwareInfo import getModelName
		model = getModelName().strip().lower()
		if model in ("h7s", "h7c", "zgemmah7"):
			return "h7"
		if model in ("zgemmah17combo", "h17combo"):
			return "h17"
		return model if model in MODELE_PORNIRE else False
	except Exception:
		return False


def _zapOcupat(nav, bara):
	"""Do not switch channels while another activity needs the tuner."""
	return (getattr(bara, "timeshift_enabled", False) or
		getattr(getattr(bara, "session", None), "pipshown", False) or
		(hasattr(nav, "getRecordings") and bool(nav.getRecordings())))


class Legatura(object):
	"""Listener in Navigation.dispatchEvent. Tests provide the clock, timer, return timer
	(temporizator_zap), log writer and whether the model has the bypass (startup)."""

	def __init__(self, ceas=None, temporizator=None, scrie=None, temporizator_zap=None, pornire=None, radacina=""):
		self.meson = None
		self._stratRaportat = False
		self.radacina = radacina
		if os.path.exists(radacina + "/sys/class/video/disable_video"):
			from Components import HdsIesireMeson
			if HdsIesireMeson.activ(radacina):
				self.meson = HdsIesireMeson
		self.decizie = Decizie(ceas, _modelPornire() if pornire is None else pornire, self.meson is not None)
		self._temporizator_zap = temporizator_zap
		self._ref_baza = None         # base channel (reference object), for safe return
		self._ref_jos = None          # next channel chosen by zapDown, until return
		self.ceas = ceas or time.monotonic
		self._temporizator = temporizator
		self._scrie = scrie
		self._ora = []
		self.nav = None

	def _ceasPornit(self, porneste):
		if self._temporizator is None:
			if not porneste:
				return
			from enigma import eTimer
			self._temporizator = eTimer()
			self._temporizator.callback.append(self._pasSigur)
		if porneste:
			self._temporizator.start(PAS_MS, False)
		else:
			self._temporizator.stop()

	def _rand(self, nivel, text, ref=None):
		acum = self.ceas()
		self._ora = [t for t in self._ora if acum - t < 3600]
		if len(self._ora) >= MAX_RANDURI_ORA:
			return
		self._ora.append(acum)
		canal = {"ref": ref} if ref else None
		if self._scrie is not None:
			self._scrie(nivel, text, canal)
			return
		from Components import HdsJurnal
		if nivel == AVERT:
			HdsJurnal.avert("zap", "decodor", text, canal)
		else:
			HdsJurnal.info("zap", "decodor", text)

	def eveniment(self, nav, ev):
		from enigma import iPlayableService
		self.nav = nav
		if ev == iPlayableService.evStart:
			self._generatie = getattr(nav, "hdsGeneratieZap", None)
			self._pid_zap = None
			self._ceasPornit(self.decizie.laStart(_refAcum(nav)))
			if self.meson:
				self._generatieVideo = getattr(nav, "hdsGeneratieZap", None)
				self._stratInitial = None
		elif ev == iPlayableService.evEnd:
			self.decizie.laEnd()
			self._ceasPornit(False)
		elif ev == iPlayableService.evVideoSizeChanged or ((self.decizie.asteapta_video or self.decizie.stare == INVATA) and ev in (
				getattr(iPlayableService, "evVideoFramerateChanged", None),
				getattr(iPlayableService, "evVideoProgressiveChanged", None),
				getattr(iPlayableService, "evVideoGammaChanged", None))):
			astepta = self.decizie.asteapta_video
			self.decizie.laEveniment()
			if astepta and self.decizie.activ():
				self._ceasPornit(True)

	def _pasSigur(self):
		"""Called by eTimer: an exception from here would reach C++ (ePython::call), so it never exits."""
		try:
			self.pas()
		except Exception as e:
			if self.decizie.pornireH7():
				self.decizie.laEnd()
				self._ceasPornit(False)
			try:
				if self.decizie.stare == ZAP_DVB:
					self.decizie.laEnd()
					self._ceasPornit(False)
				print("[HdsImagineDupaPlayer] pas: %r" % (e,))
			except Exception:
				pass

	def _verificaVideo(self, service, info, video):
		"""Use the existing main-service PTS checks, never a new polling loop."""
		d = self.decizie
		if d.t_ev is None or not video or video <= 0 or video == 0x7fffffff:
			self._stratInitial = None
			return
		if d.pts is None or self._stratInitial is None:
			self._stratInitial = self.meson.dezactivareVideo(self.radacina)
			return
		# sUser + 40 wraps at 31 bits. Reject discontinuities and stale samples.
		if not 0 < ((video - d.pts) & 0x7fffffff) <= 180000:
			return
		if self._stratRaportat and self._stratInitial == "0":
			return
		from enigma import iServiceInformation
		bara = self._bara()
		if (not bara or getattr(bara.session, "pipshown", False) or getattr(bara, "timeshift_enabled", False)
				or _standby() or _pauza(service) or (info.getInfo(iServiceInformation.sVideoPID) or 0) <= 0
				or self._generatieVideo != getattr(self.nav, "hdsGeneratieZap", None) or _refAcum(self.nav) != d.ref):
			return
		interventie, text = self.meson.verificaStratVideo(self._stratInitial, self.radacina)
		if interventie or not self._stratRaportat:
			self._rand(AVERT if interventie else INFO, text, d.ref)
			self._stratRaportat = True

	def pas(self):
		nav = self.nav
		if nav is None or not self.decizie.activ():
			self._ceasPornit(False)
			return
		from enigma import iServiceInformation
		service = nav.getCurrentService()
		info = service and service.info()
		video = info.getInfo(iServiceInformation.sUser + INFO_PTS_VIDEO) if info else -2
		if self.meson and info:
			try:
				self._verificaVideo(service, info, video)
			except Exception as e:
				print("[HdsImagineDupaPlayer] VD1: %r" % (e,))
		dvb = self.decizie.stare == ZAP_DVB
		if dvb and self._pid_zap is None and video is not None and video > 0:
			self._pid_zap = info.getInfo(iServiceInformation.sVideoPID)
		sunet = info.getInfo(iServiceInformation.sUser + INFO_PTS_SUNET) if info and not dvb else -2
		ref_text = self.decizie.ref
		blocat = _standby() or _pauza(service)
		h7 = self.decizie.pornireH7()
		if h7:
			ref = nav.getCurrentlyPlayingServiceReference()
			bara = self._bara()
			blocat = (blocat or ref is None or ref.toString() != ref_text or
				self._generatie != getattr(nav, "hdsGeneratieZap", None) or
				bara is None or getattr(bara.session, "pipshown", False) or
				getattr(bara, "timeshift_enabled", False) or bool(nav.getRecordings()))
			# The size event may have preceded evStart. A known width also
			# lets the existing post-restart check observe the first frames.
			if not blocat and info and self.decizie.t_ev is None and (info.getInfo(iServiceInformation.sVideoWidth) or 0) > 0:
				self.decizie.laEveniment()
		rez = self.decizie.pas(video, sunet, blocat)
		if rez is None:
			return
		fapta, rand = rez
		self._ceasPornit(False)
		if fapta != "reporneste":
			if rand is not None:
				self._rand(rand[0], rand[1], ref_text)
			return
		ref = nav.getCurrentlyPlayingServiceReference()
		vpid = info.getInfo(iServiceInformation.sVideoPID) if info else -1
		if ref is None or vpid is None or vpid <= 0 or (h7 and (
			ref.toString() != ref_text or vpid >= 0x1fff or (info.getInfo(iServiceInformation.sVideoWidth) or 0) <= 0)):
			self.decizie.laEnd()
			return
		if dvb:
			from Components.HdsEcranNegru import poate_relua_fta
			if (self._pid_zap != vpid or self._generatie != getattr(nav, "hdsGeneratieZap", None) or ref.toString() != ref_text
					or _refAcum(nav) != ref_text or not poate_relua_fta(service, ref)):
				self.decizie.laEnd()
				return
		if self.decizie.zap:
			if vpid >= 0x1fff or ref.toString() != ref_text:
				self.decizie.laEnd()
				return
			self._zapJos(nav, ref, rand)
			return
		self._rand(rand[0], rand[1], ref_text)
		self.decizie.marcheazaRepornirea()
		# The native call can dispatch evStart synchronously. A rejected
		# request must not label a later manual tune as a recovery.
		acceptat = False
		try:
			acceptat = not nav.playService(ref, checkParentalControl=False, forceRestart=True, adjust=False)
		except TypeError:
			if dvb:
				raise  # The call may already be executed, we do not request two restarts.
			if h7:
				raise
			nav.playService(ref, forceRestart=True)
		finally:
			if h7 and not acceptat:
				self.decizie.repornit = None

	def _bara(self):
		from Screens.InfoBar import InfoBar
		return InfoBar.instance

	def _zapJos(self, nav, baza, rand):
		"""Try one round trip from the stalled service, while it is still current."""
		bara = self._bara()
		if bara is None or not hasattr(bara, "zapDown") or _zapOcupat(nav, bara):
			self.decizie.laEnd()
			return
		ref_text = baza.toString()
		self._rand(rand[0], rand[1], ref_text)
		self.decizie.marcheazaRepornirea()
		try:
			bara.zapDown()
		except Exception as e:
			self.decizie.laEnd()
			self.decizie.repornit = None
			print("[HdsImagineDupaPlayer] zapDown: %r" % (e,))
			return
		ref = nav.getCurrentlyPlayingServiceReference()
		jos = ref.toString() if ref is not None else None
		if not jos or jos == ref_text:
			self.decizie.repornit = None          # list has only one channel: nothing to return to
			return
		self._ref_baza = baza
		self._ref_jos = jos
		self._generatie_jos = getattr(nav, "hdsGeneratieZap", None)
		if self._temporizator_zap is None:
			from enigma import eTimer
			self._temporizator_zap = eTimer()
			self._temporizator_zap.callback.append(self._zapSus)
		self._temporizator_zap.start(int(PAUZA_ZAP_S * 1000), True)

	def _zapSus(self):
		"""Return only if the temporary tune is still ours and playback is live."""
		jos, self._ref_jos = self._ref_jos, None
		baza, self._ref_baza = self._ref_baza, None
		try:
			nav = self.nav
			ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
			if (jos is None or ref is None or ref.toString() != jos or _standby() or
					self._generatie_jos != getattr(nav, "hdsGeneratieZap", None) or
					not self.decizie.repornit or self.ceas() - self.decizie.repornit[1] >= ZAP_MAX_S):
				self.decizie.repornit = None
				return
			bara = self._bara()
			if bara is None or _zapOcupat(nav, bara) or _pauza(nav.getCurrentService()):
				self.decizie.repornit = None
				return
			bara.zapUp()
			# zapUp moves list cursor, not base channel: if it hasn't reached it, it starts directly
			acum = nav.getCurrentlyPlayingServiceReference()
			if baza is not None and (acum is None or acum.toString() != baza.toString()):
				try:
					nav.playService(baza, checkParentalControl=False, adjust=False)
				except TypeError:
					nav.playService(baza)
		except Exception as e:
			self.decizie.repornit = None
			try:
				print("[HdsImagineDupaPlayer] zapUp: %r" % (e,))
			except Exception:
				pass


_legatura = None


def eveniment(nav, ev):
	"""From Navigation.dispatchEvent: a main service event. Never throws."""
	global _legatura
	try:
		if _legatura is None:
			_legatura = Legatura()
		_legatura.eveniment(nav, ev)
	except Exception as e:
		try:
			print("[HdsImagineDupaPlayer] %r" % (e,))
		except Exception:
			pass
