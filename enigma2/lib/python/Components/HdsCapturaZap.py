# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
"""Captures that follow the TV give way to a zap (FAN1612N).

Assistance 375683 (novaler4kpro 0.8.0, 13.12.2026): a subtitle / translation plugin keeps a timeshift or AAC capture of
the TV channel, as a recording without a timer, on the tuner of the TV. With one tuner set up, the zap to another
transponder got "allocate Channel: res -6" (ZapError "no resources"); the plugin stopped its capture only after the
failed allocation. Without the capture the same channel tuned at once (1.9 s).

Navigation calls `elibereaza` right before pnav.playService of a DVB channel, only when recordings are running. When the
new channel has no free tuner, the recordings on the tuner of the TV channel are stopped first (one log row each), so the
TV gets that tuner. Our own sessions (transmission to the browser, the 8001 server, the relays) have already given way
in their zap extensions, which run before this.

It fails closed: nothing is stopped while any timer holds a recording service (prepared or recording; a SWIG pointer of
a timer cannot be matched to an entry of getRecordings on the receiver, RecordTimer.gotRecordEvent), when the tuner of
the TV is not known, or when the new channel has a free tuner anyway. A recording on another tuner is never touched.
"""


def _jurnal(text):
	try:
		from Components.HdsJurnal import info
		info("tuner", "captura-zap", text)
	except Exception:
		print("[HdsCapturaZap] %s" % text)


def _tuner(service):
	"""tuner_number of a playing or recording service (iFrontendInformation.getFrontendData), or None."""
	try:
		fe = service and service.frontendInfo()
		data = fe and fe.getFrontendData()
		numar = data.get("tuner_number") if isinstance(data, dict) else None
		return numar if isinstance(numar, int) and numar >= 0 else None
	except Exception:
		return None


def tunerTv(nav):
	"""Tuner of the service now playing on the TV (before the zap stops it), or None."""
	try:
		return _tuner(nav.pnav and nav.pnav.getCurrentService())
	except Exception:
		return None


def _temporizatoareCuInregistrare(nav):
	"""True when a timer holds a recording service (prepared or running) or the list cannot be read."""
	try:
		lista = nav.RecordTimer.timer_list
	except Exception:
		return True
	try:
		for t in lista:
			if getattr(t, "justplay", False):
				continue
			if getattr(t, "record_service", None) is not None:
				return True
	except Exception:
		return True
	return False


def _liber(ref, ignora):
	"""The resource manager can give `ref` a tuner now (canAllocateChannel), the channel of `ignora` counted free."""
	try:
		from enigma import eServiceCenter, eServiceReference
		info = eServiceCenter.getInstance().info(ref)
		return bool(info and info.isPlayable(ref, ignora if ignora is not None else eServiceReference()))
	except Exception:
		return True    # unknown: stop nothing


def _text(ref):
	try:
		return ":".join(ref.toString().split(":")[:10])
	except Exception:
		return "?"


def elibereaza(nav, playref, inregistrari, tuner_tv=None, liber=_liber):
	"""Stops the recordings without a timer on the tuner of the TV when `playref` has no free tuner. -> how many."""
	if not inregistrari:
		return 0
	# the TV still plays (no zap extension stopped it): its channel counts as free and its tuner is read now; otherwise
	# the tuner read by Navigation._extensiiZap before it stopped the TV
	vechi = None
	try:
		if nav.pnav.getCurrentService():
			vechi = nav.currentlyPlayingServiceReference
	except Exception:
		vechi = None
	if vechi is not None:
		tuner_tv = tunerTv(nav)
	if tuner_tv is None or liber(playref, vechi):
		return 0
	if _temporizatoareCuInregistrare(nav):
		_jurnal("canalul %s nu are tuner liber; un temporizator inregistreaza, nu opresc nimic" % _text(playref))
		return 0
	oprite = 0
	for rec in list(inregistrari):
		if _tuner(rec) != tuner_tv:
			continue
		try:
			nav.stopRecordService(rec)
			oprite += 1
		except Exception as e:
			_jurnal("captura de pe tunerul %d nu s-a putut opri (%s)" % (tuner_tv, type(e).__name__))
	if oprite:
		_jurnal("%d inregistrari fara temporizator (capturi ale canalului de pe televizor) oprite pe tunerul %s inainte de "
			"zap pe %s, care nu avea tuner liber" % (oprite, chr(65 + tuner_tv) if tuner_tv < 26 else tuner_tv, _text(playref)))
	return oprite
