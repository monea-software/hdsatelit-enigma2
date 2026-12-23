# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsUltimaImagine.py: channel snapshot on change (PROOF OF CONCEPT, 11.11.2026, disabled by default until Eduard sees it).
#
# After zap, the decoder waits for the keyframe and synchronization (on large HD channels ~0,4 s + 0,5-1 s, measured from the stream with
# tools/stb/analiza_gop_ts.py). While waiting, the last image seen on the new channel is shown immediately, over the video, and when the live
# image arrives, the snapshot is hidden. The live image does not arrive earlier or later: what the user gains is that they see the channel
# they arrived on immediately.
#
# Setting: config.av.hds_zap_poza (Settings > Video, "Channel snapshot on change" row, and web page /video), disabled by default.
# Disabled: no snapshot is taken and nothing is shown (the module only listens to events, without work). Exception
# 3716mv430: with hold/holdtilllock and optional snapshot disabled, a frame
# reconstructed in software from the outgoing channel's stream is automatically
# kept. Same window, without VO/TDE captures or reads from video devices.
#
# Snapshots:
# - are done with grab (only channel image, -v, width WIDTH, JPEG QUALITY) on a thread, at DUPA_IMAGINE_S after the live
#   image has arrived and then once at REFACERE_S as long as the user stays on the channel; never at zap. The web capture
#   guard (Plugins/Extensions/HdsWebControl/captura_sigura.py) decides if the decoder can be read now (not after
#   startup, not in standby, not on radio, at most once every 1,5 s), the same for web and for these pictures;
# - stay ONLY in memory (FOLDER, /tmp is tmpfs): nothing on internal memory; lost on reboot; at most MAX_POZE and
#   MAX_OCTETI (the oldest are deleted); an almost empty picture (under MIN_OCTETI: black screen, unencrypted channel) is
#   not kept;
# - name: channel key (first 10 fields of the reference), without path characters.
#
# Showing: at evStart (before tuning) only the JPEG decoding starts on its ePicLoad thread (without heavy work on the enigma2
# thread, where every millisecond delays the command to the tuner); when decoding is ready (after playService s has finished),
# the snapshot is placed in the non-modal window over the entire screen, under the bars (zPosition -3) and shown. It hides:
# - on HiSilicon (/proc/msp/sync00 exists): when the driver says it has SHOWN the first frame of the zap (VidFirstPlay and
#   VidFirstPlayTime after evStart, with a margin of PRAG_INAINTE_MS, in any /proc/msp/syncNN instance: instances are created
#   on demand and remain from previous channels); read on a thread at SONDA_MS from evStart, at most TIMP_MAX_S (video event
#   arrives too late, and reading instances takes on the enigma2 thread up to ~150 ms); before it, the screen would show
#   the old held frame (zapmode "hold"); without the field in any: on the spot. If the live image is ALREADY on screen
#   when the picture is ready (file playback: first frame arrives before evStart), the picture is no longer shown;
# - On others: at the first video event (evVideoSizeChanged, evVideoFramerateChanged, evVideoProgressiveChanged);
# - anyway: after TIMP_MAX_S, at evTuneFailed, at evEnd/evStopped and at the next zap.
# File /tmp/hds-poza-fisiere (only for probes, nothing from the image puts it) also lets .ts file playback receive
# the snapshot, so that on the test receiver without an antenna one can measure with a recording.
# The times of each showing (evStart -> decoded -> shown -> drawn -> live image -> hidden) are written to
# the LOG (/tmp, last SAVED lines), for measurements.
#
# The file imports nothing from enigma on load (PC tests use functions without side effects).

import os
import threading
import time

DOSAR = "/tmp/hds-poze-canale"
JURNAL = "/tmp/hds-poza-canal.log"
PROBA_FISIERE = "/tmp/hds-poza-fisiere"
SYNC = "/proc/msp/sync00"
LATIME = 480
CALITATE = 60
MAX_POZE = 120
MAX_OCTETI = 4 * 1024 * 1024
MIN_OCTETI = 2500
DUPA_IMAGINE_S = 10
REFACERE_S = 600
TIMP_MAX_S = 4.0
SONDA_MS = 50     # Instance reading on thread; one read took 2-157 ms on the test receiver
PRAG_INAINTE_MS = 1500   # live image shown by this much before evStart = of this zap (instantaVie)
TIMP_GRAB_S = 8
PASTRATE = 200
TIPURI_RADIO = ("2", "a", "A")
_T0 = time.monotonic


def _jurnal(text):
	print("[HdsUltimaImagine] %s" % text)


def N_(text):
	return text


def _t(text):
	try:
		from Components.Language import language   # noqa: F401 (active language)
		return _(text)  # noqa: F821 (put by enigma in builtins)
	except Exception:
		return text


ETICHETA = N_("Poza canalului la schimbare")
DESCRIERE = N_("La schimbarea canalului apare pe loc ultima imagine văzută pe canalul nou, până vine imaginea vie. "
	"Pozele stau numai în memorie și se pierd la repornire.")


# ---------------------------------------------------------------- functions without side effects (PC tests)

def cheie(ref_text):
	"""A channel's key from the reference (eServiceReference text): first 10 fields, uppercase, ':' -> '_'; None for an
	empty reference. Channel name (after the 10th field) and a file path are not included."""
	if not ref_text:
		return None
	campuri = ref_text.split(":")
	if len(campuri) < 10:
		return None
	k = "_".join(c.strip().upper() for c in campuri[:10])
	if not k.replace("_", "").isalnum():
		return None
	return k


def eFisier(ref_text):
	"""True for file playback (path after the 10th field, like in recordings)"""
	campuri = (ref_text or "").split(":")
	return len(campuri) > 10 and campuri[10].startswith("/")


def eRadio(ref_text):
	campuri = (ref_text or "").split(":")
	return len(campuri) > 2 and campuri[2] in TIPURI_RADIO


def cheieFisier(ref_text):
	"""Key of a file playback (only with PROBA_FISIERE): filename, letters and digits only"""
	campuri = (ref_text or "").split(":")
	if len(campuri) <= 10:
		return None
	nume = campuri[10].rsplit("/", 1)[-1]
	k = "".join(ch for ch in nume if ch.isalnum())[:80]
	return ("F_" + k) if k else None


def calePoza(k, dosar=None):
	return os.path.join(dosar or DOSAR, k + ".jpg")


def deSters(intrari, max_poze=MAX_POZE, max_octeti=MAX_OCTETI):
	"""entries = [(name, size, mtime)]; -> names to delete (oldest first) so that at most max_poze and max_octeti
	remain"""
	ordonate = sorted(intrari, key=lambda e: e[2], reverse=True)   # newest first
	pastrate = []
	total = 0
	sterse = []
	for nume, marime, _mtime in ordonate:
		if len(pastrate) < max_poze and total + marime <= max_octeti:
			pastrate.append(nume)
			total += marime
		else:
			sterse.append(nume)
	return sterse


def primulCadruAratat(text):
	"""From /proc/msp/syncNN text: True when the driver has shown the first frame (VidFirstPlay: 1), False when not, None when the
	field is missing"""
	if not text:
		return None
	i = text.find("VidFirstPlay ")
	if i < 0:
		i = text.find("VidFirstPlay:")
		if i < 0:
			return None
	rest = text[i:i + 60].split(":", 1)
	if len(rest) < 2:
		return None
	val = rest[1].strip().split()
	if not val:
		return None
	try:
		return int(val[0].split("|")[0]) != 0
	except ValueError:
		return None


def campSync(text, nume):
	"""integer value of the `nume` field from the syncNN text ("Name :value|..."), or None"""
	i = text.find(nume + " ") if text else -1
	while i >= 0:
		rest = text[i + len(nume):i + len(nume) + 40]
		if rest[:1] in (" ", ":"):
			p = rest.split(":", 1)
			if len(p) == 2 and p[0].strip() == "":
				v = p[1].strip().split("|")[0].split()
				try:
					return int(v[0]) if v else None
				except ValueError:
					return None
		i = text.find(nume + " ", i + 1)
	return None


def stareInstanta(text):
	"""(VidFirstPlay, VidFirstPlayTime, Systime) from the text of a syncNN instance (None where missing)"""
	return campSync(text, "VidFirstPlay"), campSync(text, "VidFirstPlayTime"), campSync(text, "Systime")


def instantaVie(stari, ms_de_la_start, prag_ms=PRAG_INAINTE_MS):
	"""-> name of the syncNN instance that SHOWN the first frame of the current zap: VidFirstPlay 1 and VidFirstPlayTime
	at most prag_ms before evStart (Systime from the same read minus ms_de_la_start; same clock, ms). Threshold: on the test receiver
	(11.11.2026) during file playback, the first frame arrived 150-380 ms BEFORE Python listeners of evStart. An
	instance left from a previously watched channel does not count. "" when none; None when no instance has the
	field. states = {name: (VidFirstPlay, VidFirstPlayTime, Systime)}."""
	if not stari or all(st[0] is None for st in stari.values()):
		return None
	for nume in sorted(stari):
		a, cand, acum = stari[nume]
		if a and cand is not None and acum is not None and cand >= acum - ms_de_la_start - prag_ms:
			return nume
	return ""


def poateArata(pornit, ref_text, exista, proba_fisiere=False):
	"""-> (yes, key) at evStart: setting on, TV channel (not radio), file only with probe, existing picture"""
	if not pornit or not ref_text or eRadio(ref_text):
		return False, None
	if eFisier(ref_text):
		if not proba_fisiere:
			return False, None
		k = cheieFisier(ref_text)
	else:
		k = cheie(ref_text)
	if k is None:
		return False, k
	return bool(exista(k)), k


# ---------------------------------------------------------------- live part (on receiver)

class _Stare(object):
	def __init__(self):
		self.sesiune = None
		self.nav = None
		self.ecran = None
		self.picload = None
		self.zap = 0              # zap number (an old decoding is no longer shown)
		self.k = None             # current channel key (for pictures)
		self.decodare = None      # (zap, key) while ePicLoad decodes
		self.aratat = False
		self.viu = False          # live image has arrived (after driver, or first video event)
		self.t = {}               # current display times (ms from evStart)
		self.tStart = 0.0
		self.ceasAscunde = None
		self.ceasSonda = None
		self.ceasDesen = None
		self.ceasPoza = None
		self.grabInCurs = False
		self.lacat = threading.Lock()
		# 12.11.2026: on receivers with libreader (SF8008 and others) the driver does not support reads from /proc/msp during
		# zap, so there the picture is hidden at the first video event, like on other platforms (without probe)
		self.hisi = os.path.exists(SYNC) and not os.path.exists("/usr/bin/libreader")
		self.sondaRez = None    # (zap, name/""/None) set by the probe thread; enigma2 thread sees it on its clock
		self.hold = None        # only platforms where the driver loses the frame


_S = _Stare()


def config():
	try:
		from Components.config import config as c
		return getattr(c.av, "hds_zap_poza", None)
	except Exception:
		return None


def initConfig():
	from Components.config import config as c, ConfigYesNo
	if getattr(c.av, "hds_zap_poza", None) is None:
		c.av.hds_zap_poza = ConfigYesNo(default=False)
	return c.av.hds_zap_poza


def pornit():
	e = config()
	return bool(e is not None and e.value)


def oferit():
	"""row is shown only when grab exists (without it pictures cannot be taken)"""
	return os.path.exists("/usr/bin/grab")


def _ms():
	return int(round((_T0() - _S.tStart) * 1000.0))


def _ceas(fn):
	from enigma import eTimer
	t = eTimer()
	try:
		t.callback.append(fn)
	except AttributeError:
		t.timeout.get().append(fn)
	return t


def _opreste(t):
	if t is not None:
		try:
			t.stop()
		except Exception:
			pass


def _scrieJurnal(text):
	try:
		randuri = []
		if os.path.exists(JURNAL):
			with open(JURNAL) as f:
				randuri = f.read().splitlines()[-(PASTRATE - 1):]
		randuri.append(text)
		with open(JURNAL, "w") as f:
			f.write("\n".join(randuri) + "\n")
	except Exception as e:
		_jurnal("jurnalul: %s" % e)


# picture window: full screen, no border, below bars and below the black screen message (zPosition -2); written for 1920 and
# scaled to desktop. Skins can have <screen name="HdsUltimaImagineEcran"> with a "picture" widget.
SKIN = """<screen name="HdsUltimaImagineEcran" position="0,0" size="1920,1080" flags="wfNoBorder" zPosition="-3" backgroundColor="#00000000">
	<widget name="poza" position="0,0" size="1920,1080" zPosition="1" scale="1" />
</screen>"""


def _clasaEcran():
	from Screens.Screen import Screen
	from Components.Pixmap import Pixmap
	from Tools.ScaledSkin import scaledSkin

	class HdsUltimaImagineEcran(Screen):
		def __init__(self, session):
			self.skin = scaledSkin(SKIN, 1920)
			Screen.__init__(self, session)
			self["poza"] = Pixmap()
	return HdsUltimaImagineEcran


def _ecran():
	if _S.ecran is None and _S.sesiune is not None:
		_S.ecran = _S.sesiune.instantiateDialog(_clasaEcran())
		try:
			_S.ecran.setAnimationMode(0)
		except Exception:
			pass
	return _S.ecran


def _picload():
	if _S.picload is None:
		from enigma import ePicLoad
		_S.picload = ePicLoad()
		_S.picload.PictureData.get().append(_decodat)
		# picture is decoded at its size (WIDTH x 16:9), without resizing in the program: on the test receiver (11.11.2026) decoding
		# with resizing to 1920x1080 took 330-550 ms, more than the first live image; stretching to full screen is
		# done by the element drawing (scale="1" in
		# skin) width, height, aspect, cache, resizing (0 = simple), background
		_S.picload.setPara((LATIME, LATIME * 9 // 16, 1, 1, False, 0, "#00000000"))
	return _S.picload


def _ascunde(motiv):
	"""hide picture (if visible) and write times; an ongoing decoding remains: _decoded does not show it after the live image
	(and notes it in the log), and after a new zap or a stop it is forgotten (_atStart, _event)"""
	_opreste(_S.ceasAscunde)
	_opreste(_S.ceasSonda)
	if motiv in ("zap", "oprit"):
		_S.decodare = None
	if not _S.aratat:
		return
	_S.aratat = False
	if _S.hold is not None:
		_S.hold.aratat = False
	if _S.ecran is not None:
		_S.ecran.hide()
	_S.t["ascuns"] = _ms()
	_S.t["motiv"] = motiv
	_scrieJurnal("zap %d %s | %s" % (_S.zap, _S.k or "-", " ".join("%s=%s" % kv for kv in sorted(_S.t.items()))))


def _decodat(*args):
	"""ePicLoad finished decoding (on enigma2 thread): picture is placed and shown, if it is still the current zap"""
	d = _S.decodare
	_S.decodare = None
	if d is None or d[0] != _S.zap:
		return
	_S.t["decodat"] = _ms()
	if _S.viu:
		# live image arrived before the picture: not shown anymore
		_scrieJurnal("zap %d %s | nearatat (viu inainte) %s" % (_S.zap, _S.k or "-",
			" ".join("%s=%s" % kv for kv in sorted(_S.t.items()))))
		return
	try:
		ptr = _picload().getData()
	except Exception as e:
		_jurnal("getData: %s" % e)
		return
	if ptr is None:
		return
	rez = _S.sondaRez
	if _S.hisi and rez is not None and rez[0] == _S.zap and rez[1]:
		# probe (started at evStart) already saw the first live frame: picture not shown anymore
		_S.viu = True
		_S.t["viu"] = _ms()
		_S.t["sync"] = rez[1]
		_scrieJurnal("zap %d %s | nearatat (viu inainte, driverul) %s" % (_S.zap, _S.k or "-",
			" ".join("%s=%s" % kv for kv in sorted(_S.t.items()))))
		_programeazaPoza(DUPA_IMAGINE_S)
		return
	e = _ecran()
	e["poza"].instance.setPixmap(ptr)
	e.show()
	_S.aratat = True
	_S.t["aratat"] = _ms()
	# eWidgetDesktop draws on a 0 ms clock started at show(); a 0 ms clock started now comes after it
	if _S.ceasDesen is None:
		_S.ceasDesen = _ceas(_desenat)
	_S.ceasDesen.start(0, True)
	if _S.ceasAscunde is None:
		_S.ceasAscunde = _ceas(lambda: _ascunde("timp"))
	_S.ceasAscunde.start(int(TIMP_MAX_S * 1000), True)


def _desenat():
	if _S.aratat and "desenat" not in _S.t:
		_S.t["desenat"] = _ms()


def _fisiereSync():
	"""/proc/msp/sync00 and other instances (11.11.2026: on the test receiver playback ran on sync03, and sync00 remained unchanged;
	B saw the same on the SF8008 test receiver); searched again at every read (created and destroyed on demand)"""
	baza = os.path.dirname(SYNC)
	try:
		return sorted(os.path.join(baza, n) for n in os.listdir(baza) if n.startswith("sync") and n[4:].isdigit()) or [SYNC]
	except Exception:
		return [SYNC]


def _citesteSync(cale=None):
	try:
		with open(cale or SYNC) as f:
			return f.read()
	except Exception:
		return ""


def _stari():
	"""{name: (VidFirstPlay, VidFirstPlayTime, Systime)} for all current syncNN instances"""
	return dict((os.path.basename(c), stareInstanta(_citesteSync(c))) for c in _fisiereSync())


def _pornesteSonda():
	"""HiSilicon, at evStart, only when the channel has a picture: a thread reads instances at SONDA_MS until one has shown
	the first frame of this zap (instantaVie) or until TIMP_MAX_S. On the enigma2 thread, nothing is read from /proc
	(on the test receiver, reading instances took 2-157 ms at zap), only the result, on the _verifyProbe clock. The video event is
	not awaited: on the test receiver it arrived at 1,0-1,2 s after evStart, after the frame shown by the driver."""
	zap = _S.zap
	start = _S.tStart
	pana = start + TIMP_MAX_S
	_S.sondaRez = None

	def lucru():
		r = ""
		try:
			# until live image, at next zap, at picture hide (stop, time) or at TIMP_MAX_S
			while _S.zap == zap and not _S.viu and (_S.aratat or _S.decodare is not None) and _T0() < pana:
				# first pause: thread does not take the GIL while evStart listeners are still running (on the test receiver, with on-the-spot
				# reading, my listener climbed to 23-28 ms)
				time.sleep(SONDA_MS / 1000.0)
				r = instantaVie(_stari(), int((_T0() - start) * 1000))
				if r is None or r:
					break
		except Exception as e:
			_jurnal("sonda: %s" % e)
		if _S.zap == zap:
			_S.sondaRez = (zap, r)
	threading.Thread(target=lucru, name="HdsUltimaImagineSonda", daemon=True).start()
	if _S.ceasSonda is None:
		_S.ceasSonda = _ceas(_verificaSonda)
	_S.ceasSonda.start(SONDA_MS, False)


def _verificaSonda():
	"""on the enigma2 thread, at SONDA_MS: probe thread result; picture (if visible) is hidden when the driver has shown
	the first live frame; before picture display, the result remains for _decoded"""
	rez = _S.sondaRez
	if rez is None or rez[0] != _S.zap:
		return
	_opreste(_S.ceasSonda)
	if not _S.aratat:
		if rez[1] is not None and rez[1]:
			_S.viu = True
			_S.t["viu"] = _ms()
			_programeazaPoza(DUPA_IMAGINE_S)
		return
	r = rez[1]
	_S.t["viu"] = _ms()
	if r:
		_S.t["sync"] = r
	_S.viu = True
	_ascunde("viu" if r else ("fara-camp" if r is None else "sonda-timp"))
	_programeazaPoza(DUPA_IMAGINE_S)


def _imagineVie():
	"""first video event after evStart. On HiSilicon, while the picture is visible, the probe hides it (driver says when it SHOWN
	the frame; video event comes later); otherwise the picture is hidden now. Without picture: nothing to read, only the
	programmed channel picture; a picture still decoding is not shown (_decoded sees _S.live)."""
	if _S.viu:
		return
	_S.t["video"] = _ms()
	if _S.hisi and _S.aratat:
		return
	_S.viu = True
	_S.t["viu"] = _S.t["video"]
	_ascunde("video")
	_programeazaPoza(DUPA_IMAGINE_S)


def _programeazaPoza(secunde):
	if not pornit():
		return
	if _S.ceasPoza is None:
		_S.ceasPoza = _ceas(_fotografiaza)
	_S.ceasPoza.start(int(secunde * 1000), True)


def _fotografiaza():
	"""on enigma2 thread: decoder guard (same as web captures), then grab on a thread"""
	k = _S.k
	if not pornit() or k is None or _S.grabInCurs:
		return
	try:
		from Plugins.Extensions.HdsWebControl import captura_sigura as P
		ce, motiv = P.decide("video")
	except Exception as e:
		ce, motiv = "refuz", "paza: %s" % e
	if ce != "da":
		_jurnal("fara poza acum (%s %s)" % (ce, motiv))
		_programeazaPoza(30 if ce == "des" else REFACERE_S)
		return
	try:
		P.incepeVideo()
	except Exception:
		pass
	_S.grabInCurs = True
	threading.Thread(target=_grab, args=(k, _S.zap), name="HdsUltimaImagine").start()
	_programeazaPoza(REFACERE_S)


def _grab(k, zap):
	"""on a thread: small grab -v into a temporary file, kept only if not almost empty and if the user hasn't changed the channel
	while grab was running (otherwise the picture would be of another channel); then folder cleanup"""
	import subprocess
	try:
		os.makedirs(DOSAR, exist_ok=True)
		tmp = os.path.join(DOSAR, ".nou-%s.jpg" % k)
		t0 = _T0()
		p = subprocess.Popen(["grab", "-v", "-q", "-j", str(CALITATE), "-r", str(LATIME), tmp],
			stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
		try:
			p.wait(timeout=TIMP_GRAB_S)
		except subprocess.TimeoutExpired:
			p.kill()
			_jurnal("grab nu a terminat in %d s" % TIMP_GRAB_S)
			return
		ms = int((_T0() - t0) * 1000)
		marime = os.path.getsize(tmp) if os.path.exists(tmp) else 0
		if zap != _S.zap:
			if os.path.exists(tmp):
				os.remove(tmp)
			_jurnal("poza %s aruncata: canalul s-a schimbat cat mergea grab" % k)
		elif p.returncode == 0 and marime >= MIN_OCTETI:
			os.replace(tmp, calePoza(k))
			_jurnal("poza %s: %d octeti in %d ms" % (k, marime, ms))
		else:
			if os.path.exists(tmp):
				os.remove(tmp)
			_jurnal("poza %s nepastrata (cod %s, %d octeti, %d ms)" % (k, p.returncode, marime, ms))
		curata()
	except Exception as e:
		_jurnal("grab: %s" % e)
	finally:
		_S.grabInCurs = False


def curata(dosar=None):
	dosar = dosar or DOSAR
	try:
		intrari = []
		for n in os.listdir(dosar):
			if n.endswith(".jpg") and not n.startswith("."):
				st = os.stat(os.path.join(dosar, n))
				intrari.append((n, st.st_size, st.st_mtime))
		for n in deSters(intrari):
			os.remove(os.path.join(dosar, n))
	except Exception as e:
		_jurnal("curatenia: %s" % e)


def stergeToate(dosar=None):
	"""setting disabled: snapshots are deleted (nothing kept in memory unnecessarily)"""
	dosar = dosar or DOSAR
	try:
		for n in os.listdir(dosar):
			os.remove(os.path.join(dosar, n))
	except Exception:
		pass


def _laStart():
	_opreste(_S.ceasPoza)
	_ascunde("zap")          # of the previous zap, with its times
	_S.zap += 1
	_S.tStart = _T0()
	_S.t = {"t0": "%.3f" % _S.tStart}   # monotonic clock = /proc/uptime (for tests)
	_S.viu = False
	_S.k = None
	if not pornit():
		return
	ref = None
	try:
		r = _S.nav.getCurrentlyPlayingServiceReference()
		ref = r.toString() if r is not None else None
	except Exception:
		pass
	da, k = poateArata(True, ref, lambda x: os.path.exists(calePoza(x)), os.path.exists(PROBA_FISIERE))
	_S.k = k
	if not da:
		return
	_S.decodare = (_S.zap, k)
	try:
		if _picload().startDecode(calePoza(k)):
			# ePicLoad is still decoding the previous zap's picture (very frequent zaps): no picture for this zap
			_S.decodare = None
			_S.t["ocupat"] = 1
	except Exception as e:
		_S.decodare = None
		_jurnal("decodarea: %s" % e)
	if _S.hisi and _S.decodare is not None:
		_pornesteSonda()
	_S.t["start"] = _ms()


def _eveniment(ev):
	try:
		from enigma import iPlayableService as I
		if _S.hold is not None and _holdAuto():
			_S.hold.eveniment(ev, I)
			return
		if ev == I.evStart:
			_laStart()
		elif ev in (I.evVideoSizeChanged, getattr(I, "evVideoFramerateChanged", -100),
				getattr(I, "evVideoProgressiveChanged", -101)):
			if pornit():
				_imagineVie()
		elif ev in (I.evTuneFailed, I.evEnd, I.evStopped):
			_opreste(_S.ceasPoza)
			_ascunde("oprit")
	except Exception as e:
		_jurnal("evenimentul %s: %s" % (ev, e))


def _pregateste():
	"""window and picture decoder made beforehand (at setting startup), not at the first zap: otherwise the first zap would make
	them on the enigma2 thread, at evStart"""
	try:
		_ecran()
		_picload()
	except Exception as e:
		_jurnal("pregatirea: %s" % e)


def _schimbat(element):
	if _S.hold is not None:
		_S.hold.opreste()
	if not element.value:
		_ascunde("oprit")
		_opreste(_S.ceasPoza)
		stergeToate()
		return
	_pregateste()
	if _S.nav is not None and _S.k is None:
		# started now: first picture of the current channel after DUPA_IMAGINE_S
		try:
			r = _S.nav.getCurrentlyPlayingServiceReference()
			ref = r.toString() if r is not None else None
			_S.k = cheie(ref) if ref and not eFisier(ref) and not eRadio(ref) else None
		except Exception:
			_S.k = None
		_programeazaPoza(DUPA_IMAGINE_S)


def porneste(session):
	"""from mytest.py, at interface startup: setting and link to service events"""
	e = initConfig()
	_S.sesiune = session
	_S.nav = getattr(session, "nav", None)
	try:
		from Components.SystemInfo import SystemInfo
		SystemInfo["HdsZapPoza"] = oferit()
	except Exception:
		pass
	if _S.nav is not None:
		_S.nav.event.append(_eveniment)
	e.addNotifier(_schimbat, initial_call=False)
	model_propriu = _modelCadruPropriu()
	api_proprie = model_propriu and _apiCadruPropriu()
	if model_propriu and not api_proprie:
		_jurnal("cadrul propriu asteapta suportul nativ hdsReleaseForZap; fara flux auxiliar")
	if api_proprie:
		try:
			hold = _CadruPregatit()
			hold.porneste()
			_S.hold = hold
		except Exception as err:
			_jurnal("pregatirea cadrului propriu: %s" % err)
	if e.value:
		_pregateste()
	return e


# The 3716mv430 driver clears the window even in hold. Other models remain
# on the driver's mechanism. The new channel picture setting remains distinct.
def cadruPropriuPe(model):
	return (model or "").strip().lower() in ("h8", "zgemmah82h", "zgemmah82hplus")


def _modelCadruPropriu():
	try:
		with open("/proc/stb/info/model") as f:
			return cadruPropriuPe(f.read())
	except OSError:
		return False


def _alegereHold():
	try:
		from Components.config import config as c
		return c.av.hds_zapmode.value in ("hold", "holdtilllock")
	except Exception:
		return False


def _apiCadruPropriu():
	# stop() alone leaves PMT/EIT and the tuner alive until the recording
	# is destroyed. We do not start a reader on a binary without explicit release.
	try:
		from enigma import iRecordableServicePtr
		return callable(getattr(iRecordableServicePtr, "hdsReleaseForZap", None))
	except ImportError:
		return False


def _tv(ref):
	return bool(ref and cheie(ref) and ref.startswith("1:") and not eRadio(ref)
		and not any(ref.split(":")[10:]))


def _holdAuto():
	# The optional new channel picture keeps its choice and mechanism.
	return _alegereHold() and not pornit()


class _CadruPregatit:
	"""Same screen, with an already decoded pixmap of the outgoing channel.

	The auxiliary thread does not touch enigma objects. The zap path only moves
	references and shows the ready pixmap; capture, files and decoding are at rest.
	"""
	def __init__(self):
		import json  # warmed up before any publication on the zap path
		self.generatie = 0
		self.faza = 0
		self.ultim = None
		self.vazut = None
		self.gata = None
		self.decodare = None
		self.pic = None
		self.proces = None
		self.ceas = None
		self.inZap = False
		self.ref = None
		self.termen = 0.0
		self.eroare = None
		self.aratat = False
		self.inceput = 0.0
		self.ultimaVez = 0.0
		self.control = None
		self.comanda = None
		self.serverFlux = None
		self.portFlux = None
		self.raportCadru = None
		self.raportDecodat = None
		self.capaceOSD = []
		self.radaciniOSD = []
		self.transparente = []
		self.initializarePana = 0.0
		self.apiGresita = False
		self.rezervaFlux = None
		self.auxiliarTerminat = False

	def cautaOSD(self):
		# InfoBar/subtitle windows have a background with zero alpha, but in immediate
		# composition they can crop the entire rectangle beneath them. Only
		# while showing the frame, leave the area without widgets towards its window.
		if self.aratat:
			return
		import sys
		mod = sys.modules.get("Screens.InfoBar")
		bar = getattr(getattr(mod, "InfoBar", None), "instance", None)
		roots = []
		for screen in (bar, getattr(bar, "subtitle_window", None)):
			w = getattr(screen, "instance", None)
			if w is not None:
				roots.append(w)
		if len(roots) == len(self.radaciniOSD) and all(a is b for a, b in zip(roots, self.radaciniOSD)):
			return
		self.inchideOSD()
		self.radaciniOSD = roots
		self.capaceOSD = [w for root in roots for w in (root, root.child())]

	def deschideOSD(self):
		if self.transparente:
			return
		self.transparente = [(w, w.isTransparent()) for w in self.capaceOSD]
		for w, _old in self.transparente:
			w.setTransparent(1)

	def inchideOSD(self):
		old, self.transparente = self.transparente, []
		for w, transparent in old:
			try:
				w.setTransparent(transparent)
			except RuntimeError:
				pass  # screen closed in the meantime; others get their state back

	def fluxPropriu(self, ses):
		return self.portFlux is not None and ses.adresa == ("127.0.0.1", self.portFlux)

	def leagaFlux(self):
		"""Guard only for our reader, on the existing server instance.

		Recording creation runs on GUI. A request left in the queue after
		zap must not take the old channel's tuner again.
		"""
		import sys
		mod = sys.modules.get("Hds.DabT2.server8001")
		s = mod.obtine() if mod is not None else None
		if s is None:
			self.serverFlux = None
			return
		if s is self.serverFlux:
			return
		porneste = s._porneste_inregistrarea
		opreste = s._opreste_inregistrarea
		def oprit(ses):
			rec = getattr(ses, "rec", None) if self.fluxPropriu(ses) else None
			rez = opreste(ses)
			if rec is not None:
				try:
					if rec.hdsReleaseForZap() != 0:
						raise RuntimeError("eliberarea nativa a refuzat cititorul oprit")
				except Exception as err:
					self.apiGresita = True
					self.eroare = str(err)
			return rez
		def pazit(ses):
			if self.fluxPropriu(ses):
				if not (not self.apiGresita and _holdAuto() and self.faza in (1, 3) and cheie(ses.ref) == cheie(self.ref)):
					ses.eroare = "cititorul cadrului a plecat"
					s._opreste_inregistrarea(ses)
					return
			return porneste(ses)
		s._porneste_inregistrarea = pazit
		s._opreste_inregistrarea = oprit
		self.serverFlux = s

	def lasaFlux(self):
		# We do not close user VLC/relay/recording sessions.
		self.leagaFlux()  # server can be recreated upon network access change
		s = self.serverFlux
		if s is not None:
			for ses in list(s.sesiuni):
				if self.fluxPropriu(ses) and not ses.oprita.is_set():
					s._opreste_inregistrarea(ses)
					s._porneste_ceasul()

	def publica(self):
		"""Non-blocking UNIX datagram, without capture or wait on the zap path."""
		mem = self.control
		faza = 0 if self.apiGresita else self.faza
		cmd = (self.generatie, faza, self.inceput, self.ref)
		if faza in (1, 3) and self.serverFlux is None:
			return  # we do not open the stream until the session guard is installed
		if mem is None or self.comanda == cmd:
			return
		import json
		data = json.dumps(cmd, ensure_ascii=True).encode("ascii")
		if len(data) > 2048:
			return
		try:
			if mem.send(data) == len(data):
				self.comanda = cmd
		except (ValueError, OSError):
			pass

	def porneste(self):
		from enigma import ePicLoad
		_ecran()
		self.pic = ePicLoad()
		self.pic.setPara((LATIME, LATIME * 9 // 16, 1, 1, False, 0, "#00000000"))
		self.pic.PictureData.get().append(self.decodat)
		self.ceas = _ceas(self.verifica)
		self.ceas.start(100, False)
		# Link remains on our instance, after nav access controls.
		nav = _S.nav
		reda = nav._redaChannelZap
		stop = nav.stopService

		def inainte(ref, playref, *args, **kw):
			try:
				if _S.hold is self:
					self.inainte(playref.toString() if playref is not None else None)
			except Exception as err:
				self.eroare = str(err)
				try:
					self.opreste()
				except Exception:
					pass
			self.inZap = True
			try:
				return reda(ref, playref, *args, **kw)
			finally:
				self.inZap = False

		def opreste(*args, **kw):
			try:
				self.opreste()
			except Exception as err:
				self.eroare = str(err)
			return stop(*args, **kw)

		nav._redaChannelZap = inainte
		nav.stopService = opreste
		threading.Thread(target=self.lucru, name="HdsCadruPregatit", daemon=True).start()

	def lucru(self):
		import json
		import subprocess
		import tempfile
		import shutil
		import socket
		dosar = tempfile.mkdtemp(prefix="hds-cadru-")
		mem = copil = rezerva = None
		try:
			# We reserve the connection identity before any GUI command.
			# Socket does not listen or transmit; child uses the same port.
			rezerva = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
			self.rezervaFlux = rezerva
			rezerva.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
			rezerva.bind(("127.0.0.1", 0))
			self.portFlux = rezerva.getsockname()[1]
			mem, copil = socket.socketpair(socket.AF_UNIX, socket.SOCK_DGRAM)
			mem.setblocking(False)
			self.comanda = None
			self.control = mem
			cale = os.path.join(os.path.dirname(__file__), "HdsCadruHiSilicon.py")
			# sys.executable can be enigma2 in an embedded interpreter.
			self.proces = subprocess.Popen(["/usr/bin/python3", "-u", cale, dosar, str(copil.fileno()), str(self.portFlux)],
				stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
				universal_newlines=True, bufsize=1, pass_fds=(copil.fileno(),),
				env=dict(os.environ, MALLOC_ARENA_MAX="1"))
			copil.close()
			self.ultimaVez = _T0()
			threading.Thread(target=self.pazeste, args=(self.proces,), name="HdsCadruPaza", daemon=True).start()
			while True:
				while True:
					line = self.proces.stdout.readline()
					if not line:
						raise RuntimeError("auxiliarul capturii s-a oprit (cod %s)" % self.proces.wait(timeout=1))
					try:
						self.raspuns(json.loads(line))
						break
					except ValueError:
						pass  # some SDKs write diagnostics to stdout
		except Exception as e:
			self.eroare = str(e)
		finally:
			self.control = None
			if mem is not None:
				mem.close()
			if copil is not None:
				copil.close()
			if self.proces is not None:
				try:
					self.proces.stdin.close()
				except (OSError, ValueError):
					pass
				try:
					self.proces.wait(timeout=4)
				except subprocess.TimeoutExpired:
					self.proces.kill()
					self.proces.wait()
			shutil.rmtree(dosar, ignore_errors=True)
			# Identity remains reserved until GUI stops/releases including
			# the session whose HTTP EOF is still in the queue.
			self.auxiliarTerminat = True

	def incheieAuxiliar(self):
		if not self.auxiliarTerminat:
			return
		self.apiGresita = True
		self.opreste()
		if self.rezervaFlux is not None:
			self.rezervaFlux.close()
			self.rezervaFlux = None
		self.portFlux = None
		self.auxiliarTerminat = False

	def raspuns(self, r):
		if r.get("fatal"):
			raise RuntimeError(r["fatal"])
		self.ultimaVez = _T0()
		self.initializarePana = self.ultimaVez + 20 if r.get("initializare") else 0.0
		# Heartbeats can arrive several times between two busy GUI clocks.
		# They confirm process life, do not replace the frame not yet taken.
		if r.get("cale") or r.get("eroare"):
			self.ultim = r
			if r.get("cale") and self.raportCadru != r.get("generatie"):
				self.raportCadru = r.get("generatie")
				_jurnal("cadru software primit: generatie %s" % self.raportCadru)

	def pazeste(self, proces):
		# The SDK cannot keep an orphan process or a blocked pipe indefinitely.
		ultim = _T0()
		self.ultimaVez = ultim  # and the first guard scheduling can come late
		while proces.poll() is None:
			acum = _T0()
			if acum - ultim > 1.5:
				# The guard also uses GIL. After a long native GUI
				# call, the reader first gets time to drain child responses.
				self.ultimaVez = acum
			ultim = acum
			if acum - self.ultimaVez > 4.0 and acum > self.initializarePana:
				_jurnal("paznicul auxiliarului: fara bataie %.1f s" % (acum - self.ultimaVez))
				proces.kill()
				return
			time.sleep(0.5)

	def decodat(self, *args):
		d = self.decodare
		self.decodare = None
		if d is not None and d[0] == self.generatie and self.faza == 1:
			ptr = self.pic.getData()
			if ptr is not None:
				self.gata = (ptr, d[1], self.ref)
				if self.raportDecodat != self.generatie:
					self.raportDecodat = self.generatie
					_jurnal("cadru software pregatit: generatie %s" % self.generatie)
			else:
				_jurnal("cadru software: ePicLoad fara imagine")

	def verifica(self):
		self.incheieAuxiliar()
		if self.eroare is not None:
			_jurnal("cadrul propriu: %s" % self.eroare)
			self.eroare = None
		if not _holdAuto() or self.apiGresita:
			self.opreste()
			self.publica()
			return
		self.cautaOSD()
		try:
			self.leagaFlux()
		except Exception as err:
			self.eroare = "paza fluxului: %s" % err
			self.opreste()
			return
		if self.aratat and _T0() >= self.termen:
			self.ascunde("hold-timp")
			self.gata = None
		if self.faza == 0:
			# And after mute -> hold change during a live channel.
			try:
				r = _S.nav.getCurrentlyPlayingServiceReference()
				ref = r.toString() if r is not None else None
				if _tv(ref):
					self.ref, self.faza = ref, 1
			except Exception:
				pass
		if not self.aratat:
			if self.faza == 1 and self.gata is not None and _T0() - self.gata[1] <= 3.0:
				self.deschideOSD()  # preparation at rest, not on key press
			else:
				self.inchideOSD()
		self.publica()
		r = self.ultim
		if r is None or r is self.vazut or r.get("generatie") != self.generatie:
			return
		self.vazut = r
		if r.get("eroare"):
			_jurnal("cadrul software: %s" % r["eroare"])
		if not r.get("cale"):
			return
		if self.faza in (2, 3) and r.get("viu"):
			_S.viu = True
			self.ascunde("hold-viu")
			self.faza = 1
			self.publica()
		if self.faza == 1 and self.decodare is None:
			self.decodare = (self.generatie, r["t"])
			if self.pic.startDecode(r["cale"]):
				self.decodare = None

	def inainte(self, ref):
		t = _T0()
		self.lasaFlux()  # old player still exists; we do not wait for HTTP EOF
		stop_ms = (_T0() - t) * 1000
		gata = self.gata
		poate = (_holdAuto() and _tv(ref) and ref != self.ref and gata is not None
			and gata[2] == self.ref and t - gata[1] <= 3.0)
		if not poate and _holdAuto() and _tv(ref) and ref != self.ref:
			self.eroare = "cadru negata: faza %s, cache %s, varsta %s" % (self.faza,
				bool(gata), round(t - gata[1], 3) if gata else None)
		self.generatie += 1
		self.inceput = t
		self.gata = None
		self.ref = ref
		self.faza = 2 if _holdAuto() and _tv(ref) else 0
		self.publica()
		if not poate:
			if not (self.aratat and self.faza == 2):
				self.ascunde("hold-zap")
			return
		_S.zap += 1
		_S.tStart, self.termen = t, t + 6.0
		_S.viu = False
		_S.t = {"copie_primita_ms": round((t - gata[1]) * 1000, 3), "tip_cadru": "cheie-software",
			"flux_oprit_ms": round(stop_ms, 3)}
		_S.k = cheie(ref)
		if not self.aratat:
			self.deschideOSD()
		_S.ecran["poza"].instance.setPixmap(gata[0])
		_S.ecran.show()
		_S.aratat = True
		self.aratat = True
		# Publish the drawing before the native call, which can keep the thread busy.
		from enigma import getDesktop
		desen = _T0()
		getDesktop(0).paint()
		_S.t["desen_ms"] = round((_T0() - desen) * 1000, 3)
		_S.t["hold_pregatit_ms"] = round((_T0() - t) * 1000, 3)

	def opreste(self):
		self.lasaFlux()
		if self.faza == 0 and self.ref is None and not self.aratat:
			return
		self.generatie += 1
		self.faza = 0
		self.gata = None
		self.ref = None
		self.publica()
		self.ascunde("hold-oprit")

	def ascunde(self, motiv):
		self.inchideOSD()
		if self.aratat:
			self.aratat = False
			_ascunde(motiv)

	def eveniment(self, ev, I):
		if ev == I.evStart:
			# _redaChannelZap started the transition before stopping the old channel.
			self.gata = None
		elif ev in (I.evVideoSizeChanged, getattr(I, "evVideoFramerateChanged", -100),
				getattr(I, "evVideoProgressiveChanged", -101)):
			if self.faza == 2:
				self.faza = 3  # event + new software frame, not the remaining size
				self.publica()
		elif ev == I.evTuneFailed or (ev in (I.evEnd, I.evStopped) and not self.inZap):
			self.opreste()
