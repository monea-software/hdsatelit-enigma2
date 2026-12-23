# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsPrimaImagine.py: "Fast first image" on HiSilicon receivers with the libreader platform program (Octagon SF8008
# and SF8008 MINI, Uclan Ustym 4K PRO, Amiko Viper 4K V10 and others with /usr/bin/libreader).
#
# The synchronization driver (hi_sync.ko) has the bQuickOutput field on each /proc/msp/syncNN instance: with 1, the first
# decoded frame is shown immediately (and stays there until movement starts); with 0, the decoded frame waits for the channel
# clock (PCR) to catch it. On the test receiver (SF8008, 11.11.2026), libreader puts the live channel instance on 0 at EVERY decoder
# start, and the first decoded frame waited 269-815 ms (median ~550) until it was shown; written back to 1 after the
# decoder started, the frame appears as it is decoded. On Viper 4K V20/V30/V40 (without libreader) it is already 1.
# zapmode does not change it (tested with all four values). Measured on test receiver SF8008 (12.11.2026, ms from zap command, medians):
# unencrypted channels 2105 -> 1711 and 2489 -> 1791, OSCam (SAT.1 HD) 2451 -> 2186, SoftCSA 2889 -> 2496, fast zaps (~1 s
# between them) 1948 -> 1440; decoding is the same, ErrFrame 0, key -> tuner without constant change.
#
# How (only WRITES, never reads from /proc/msp during zap: the SF8008 driver does not support reads then):
# - syncNN instances are found from the /proc/msp folder list (not from their content) at startup and again after
#   LINISTE_S without zap; libreader creates them at its startup (on the SF8008 sync00-03 test receiver from the beginning);
# - from evTunedIn (signal caught; decoder starts after it, from remembered PIDs or after PMT) until the first video event
#   (first decoded frame; and evStart, evEnd, evTuneFailed stop), at most TIMP_MAX_S, a thread writes "bQuickOutput = true"
#   in ALL instances at PAS_S: the live channel one is the only one on 0, the others are already 1, so there is no need to
#   find out which one it is (that would require a read); a write can wait for the driver (on the SF8008 test receiver sometimes ~200 ms), that's
#   why few writes, rare (at SoftCSA the first video event comes only with the image, so the thread runs until the
#   deadline);
# - an instance that does not exist (anymore) is skipped on this zap; another write error = zap with
#   error; after MAX_ZAPURI_EROARE consecutive zaps with errors, writing stops until the interface restarts (back
#   to the platform way), with a row
# in the log. Setting: config.av.hds_prima_imagine (Settings > Video, "Fast first image" row, and /video page),
# enabled by default only on SF8008 and SF8008 MINI (MODELE_PORNITE), shown only where libreader exists. /tmp/hds-zap-vechi (like zap measurement: all zap
# changes at once) or /tmp/hds-prima-imagine-veche (only this one) stops writing, for before/after measurements on
# the same boot.
#
# The file imports nothing from enigma on load (PC tests use functions without side effects).

import os
import threading
import time

MSP = "/proc/msp"
LIBREADER = "/usr/bin/libreader"
ZAP_VECHI = "/tmp/hds-zap-vechi"
PROBA_OPRITA = "/tmp/hds-prima-imagine-veche"    # only for A/B testing of this module
COMANDA = b"bQuickOutput = true\n"
PAS_S = 0.1          # SF8008 test receiver, 12.11.2026: same gain as at 25 ms / 3 s, with 24-56 writes per zap instead of 80-380
TIMP_MAX_S = 1.5     # from evTunedIn; decoder starts 10-250 ms after lock
LINISTE_S = 10.0
MAX_ZAPURI_EROARE = 3
_T0 = time.monotonic


def _jurnal(text):
	print("[HdsPrimaImagine] %s" % text)


def N_(text):
	return text


ETICHETA = N_("Prima imagine rapidă")
DESCRIERE = N_("La schimbarea canalului primul cadru apare imediat ce e decodat și stă pe loc până pornește mișcarea, "
	"cu până la o jumătate de secundă mai devreme. Oprește dacă imaginea apare greșit la schimbarea canalului.")


# ---------------------------------------------------------------- functions without side effects (PC tests)

def instante(nume):
	"""from the names of its /proc/msp entries: paths of syncNN instances, in order"""
	return [os.path.join(MSP, n) for n in sorted(nume) if n.startswith("sync") and n[4:].isdigit()]


def oferitPe(msp_exista, libreader_exista):
	"""only on HiSilicon (/proc/msp) with the libreader platform program"""
	return bool(msp_exista and libreader_exista)


# ---------------------------------------------------------------- live part

class _Stare(object):
	def __init__(self):
		self.nav = None
		self.instante = []
		self.zap = 0
		self.activ = False          # the thread writes (between evTunedIn and the first video event)
		self.pana = 0.0
		self.fir = None
		self.firZap = -1           # the current thread's zap (a single thread per zap)
		self.eroriLaRand = 0
		self.oprit = False          # stopped until restart, after errors
		self.ceasLiniste = None
		self.scrieri = 0            # how many successful writes (for tests and log)
		self.citireInstante = None


_S = _Stare()


def config():
	try:
		from Components.config import config as c
		return getattr(c.av, "hds_prima_imagine", None)
	except Exception:
		return None


# enabled by default only where measurement showed gain (SF8008 on the test receiver; SF8008 MINI is the same board and same
# driver); on other receivers with libreader the row exists, but is disabled until measured (coordinator, 12.11.2026)
MODELE_PORNITE = ("sf8008", "sf8008m")


def pornitaDinFabrica(model):
	return (model or "").strip().lower() in MODELE_PORNITE


def initConfig():
	from Components.config import config as c, ConfigYesNo
	if getattr(c.av, "hds_prima_imagine", None) is None:
		try:
			from Components.SystemInfo import BoxInfo
			model = BoxInfo.getItem("model") or ""
		except Exception:
			model = ""
		c.av.hds_prima_imagine = ConfigYesNo(default=pornitaDinFabrica(model))
	return c.av.hds_prima_imagine


def oferit():
	return oferitPe(os.path.isdir(MSP), os.path.exists(LIBREADER))


def pornit():
	e = config()
	return (bool(e is not None and e.value) and not _S.oprit and not os.path.exists(ZAP_VECHI)
		and not os.path.exists(PROBA_OPRITA) and not _asteaptaStabil())


def _asteaptaStabil():
	from Components.VideoOutput import zapAsteaptaStabil
	return zapAsteaptaStabil()


def _citesteInstante():
	"""list of instances from the /proc/msp folder (only entry names, not their content)"""
	try:
		return instante(os.listdir(MSP))
	except OSError:
		return []


def _instanteCitite(date, eroare):
	if eroare is None:
		_S.instante = date
		_jurnal("instantele: %s" % ", ".join(os.path.basename(c) for c in date))
	else:
		_jurnal("lista instantelor: %s" % eroare)


def _listeaza():
	"""One read in progress; the old list remains available until the new one arrives."""
	if _S.citireInstante is None:
		from Components.HdsDateFundal import Citire
		_S.citireInstante = Citire(_citesteInstante, _instanteCitite)
	_S.citireInstante.cere()


def _scrie(cale):
	"""-> True written, None missing instance, False other error"""
	try:
		fd = os.open(cale, os.O_WRONLY | getattr(os, "O_BINARY", 0))
	except OSError as e:
		return None if e.errno == 2 else False
	try:
		os.write(fd, COMANDA)
		return True
	except OSError:
		return False
	finally:
		os.close(fd)


def _lucreaza(zap):
	"""the thread: writes to all instances at PAS_S as long as the zap is the same and writing is active"""
	erori = 0
	reusite = 0
	cai = list(_S.instante)
	while _S.zap == zap and _S.activ and _T0() < _S.pana and cai and not _asteaptaStabil():
		for cale in list(cai):
			if _asteaptaStabil():
				break
			r = _scrie(cale)
			if r is None:
				cai.remove(cale)
			elif r:
				reusite += 1
			else:
				erori += 1
		time.sleep(PAS_S)
	_S.scrieri += reusite
	if erori and not reusite:
		_S.eroriLaRand += 1
		_jurnal("zap %d: scrierea in /proc/msp/syncNN a esuat (%d erori)" % (zap, erori))
		if _S.eroriLaRand >= MAX_ZAPURI_EROARE:
			_S.oprit = True
			_jurnal("oprita pana la repornirea interfetei, dupa %d zap-uri la rand cu erori: felul platformei"
				% _S.eroriLaRand)
	elif reusite:
		_S.eroriLaRand = 0


def _incepe():
	"""evTunedIn: writing starts on a thread"""
	if not pornit() or not _S.instante:
		return
	_S.activ = True
	_S.pana = _T0() + TIMP_MAX_S
	zap = _S.zap            # a thread left over from the previous zap stops itself (different zap number)
	if _S.fir is not None and _S.fir.is_alive() and _S.firZap == zap:
		return              # second evTunedIn in the same zap: its thread is already writing (deadline is extended)
	_S.firZap = zap
	_S.fir = threading.Thread(target=_lucreaza, args=(zap,), name="HdsPrimaImagine")
	_S.fir.daemon = True
	_S.fir.start()


def _opreste():
	_S.activ = False


def _laLiniste():
	_listeaza()


def _ceas(fn):
	from enigma import eTimer
	t = eTimer()
	t.callback.append(fn)
	return t


def _eveniment(ev):
	try:
		from enigma import iPlayableService as I
		if ev == I.evStart:
			_opreste()
			_S.zap += 1
			if _S.ceasLiniste is not None:
				_S.ceasLiniste.start(int(LINISTE_S * 1000), True)
		elif ev == I.evTunedIn:
			_incepe()
		elif ev in (I.evVideoSizeChanged, getattr(I, "evVideoFramerateChanged", -100),
				getattr(I, "evVideoProgressiveChanged", -101), I.evEnd, I.evTuneFailed, I.evStopped):
			_opreste()
	except Exception as e:
		_jurnal("evenimentul %s: %s" % (ev, e))


def porneste(session):
	"""from mytest.py, at interface startup: the setting and, only where offered, the link to service events"""
	e = initConfig()
	of = oferit()
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsPrimaImagine"] = of
	except Exception:
		pass
	if not of:
		return e
	_listeaza()
	_S.nav = getattr(session, "nav", None)
	if _S.nav is not None:
		_S.nav.event.append(_eveniment)
	try:
		_S.ceasLiniste = _ceas(_laLiniste)
	except Exception:
		_S.ceasLiniste = None
	return e
