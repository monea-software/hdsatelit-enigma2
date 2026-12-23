# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""/web/stream?StreamService=<reference>: channel for transtreamproxy (transcoding to phone, Vu+ with encoder).

transtreamproxy (GPL-3, github.com/oe-mirrors/filestreamproxy, transtreamproxy branch; added to image by
vuplus-transtreamproxy.bbappend from the image layer, started on port 8002 by the hds-transcodare service) receives
the phone request and requests the channel from the receiver's web interface: GET /web/stream?StreamService=<reference>
on 127.0.0.1:80, HTTP/1.0, without Host. The response it reads (Demuxer.cpp, parse_webif_response; old Enigma2 web
interface streaming protocol): lines "+<demux>:<pid hex>:<type>,<pid hex>:<type>,..." (pat, pmt, video, audio, subtitle,
pcr, text), the last line starting with "+" being the valid one; the connection remains open while transcoding,
and when it closes, the tune stops here. "-SERVICE ERROR:-<reason>" = channel does not start (transtreamproxy
retries a few times, then tells the phone 503). transtreamproxy waits for the response about 3s on a connection;
when the tune takes longer, it requests again on a new connection and leaves the old one open: the new request for
the same channel takes over the session tune that hasn't provided PIDs yet (_Sesiune.preia).

The tuner is taken by an enigma2 stream recording: eServiceCenter.record + prepareStreaming + start hold the tune and PMT
tables, without a file and without a demux reader (eDVBServiceRecord::doRecord does not record for streaming);
transtreamproxy opens /dev/dvb/adapter0/demuxN and the encoder /dev/bcm_enc0 itself. Like server 8001
(Hds/DabT2/server8001.py), the recording does not appear in the recordings list.

PRIORITY: TV and recordings win, as with other network streams (Components/HdsTransmisie.py, lib/dvb/hdscedare.h):
the recording is marked as one that yields to zap (setYieldsToZap, the channel list does not gray out channels
because of it), and as long as sessions exist, Navigation.playServiceExtensions and recordServiceExtensions
immediately stop sessions on another transponder before a zap or a real recording. On the same transponder (tuner
is shared) nothing stops. For a group of alternatives with no free alternative, Navigation.grupFaraTuner (_laGrup) stops
sessions that are not on the transponder of any alternative, only as much as needed.

GATE: only from the receiver itself (127.0.0.1, ::1; treceFaraParola, called from aplicatii_web._poarta): no password
when the user hasn't set a password for the interface at home; with a password set, transtreamproxy sends the
phone's Authorization header, and the usual gate verifies it. Connections from outside the home are stopped beforehand
by hds-transcodare-poarta (port 8002).

THREAD: everything on the enigma2 thread (render_GET, eTimer, notifyFinish). The file imports nothing from enigma2
at load: PC tests provide their own FACTORY.
"""
import re

SONDAJ_MS = 500            # how often PIDs are read (sent only when they change).
PORNIRE_MAX_MS = 20000     # no PIDs in this much time from startup: channel does not start (no signal, tuner busy).
SESIUNI_MAX = 2            # Vu+ board encoders have one or two outputs.

REF_BUNA = re.compile(r"^1:0:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:"
	r"[0-9A-Fa-f]{1,8}:0:0:0:$")

_SESIUNI = []              # live sessions (enigma2 thread)
_EXTENSII = [False]


def _jurnal(text):
	print("[HdsWebControl] transcodare: %s" % text)


def esteCererea(request):
	"""Request path (without ?...) is /web/stream."""
	cale = getattr(request, "path", b"") or b""
	if not isinstance(cale, bytes):
		cale = str(cale).encode("latin-1", "replace")
	return cale.split(b"?", 1)[0].rstrip(b"/") == b"/web/stream"


def treceFaraParola(request, L, adresa, esteReceptorul):
	"""True for transtreamproxy on the receiver (127.0.0.1 or ::1), on /web/stream, when the user hasn't set a password for the
	interface at home."""
	try:
		return bool(esteCererea(request) and esteReceptorul(adresa) and not L.codAcasa())
	except Exception as e:
		_jurnal("poarta: %r" % (e,))
		return False


def refCurata(text):
	"""DVB service reference from StreamService (with %3A or :), or None."""
	ref = (text or "").strip().replace("%3A", ":").replace("%3a", ":")
	if len(ref.split(":")) == 10:
		ref += ":"                           # without the last two colons, as in some applications.
	return ref if REF_BUNA.match(ref) else None


def randul(date):
	"""getStreamingData() (dict with demux and pids = [(pid, type), ...]) -> "+<demux>:<pid>:<type>,...\\n", or None
	when the tune is not ready (None, no demux, no PIDs)."""
	if not isinstance(date, dict):
		return None
	demux = date.get("demux")
	pids = date.get("pids") or []
	try:
		demux = int(demux)
	except (TypeError, ValueError):
		return None
	if not 0 <= demux <= 9:      # transtreamproxy reads a single digit.
		return None
	parti = []
	for x in pids:
		try:
			pid, tip = int(x[0]), str(x[1])
		except (TypeError, ValueError, IndexError):
			continue
		if 0 <= pid <= 0x1fff and tip and "," not in tip and ":" not in tip:
			parti.append("%x:%s" % (pid, tip))
	if not parti:
		return None
	return "+%d:%s\n" % (demux, ",".join(parti))


def _transponder(ref):
	"""(tsid, onid, namespace) from the reference, for the "same tuner?" question."""
	parti = (ref or "").split(":")
	if len(parti) < 7:
		return None
	try:
		return tuple(int(x, 16) for x in parti[4:7])
	except ValueError:
		return None


def _refText(ref):
	try:
		return ref.toString()
	except Exception:
		return str(ref or "")


class _Fabrica(object):
	"""What the module takes from enigma2 (on the receiver). Tests provide another."""

	def record(self, ref):
		from enigma import eServiceCenter, eServiceReference
		return eServiceCenter.getInstance().record(eServiceReference(ref))

	def ceas(self, functie):
		from enigma import eTimer
		t = eTimer()
		t.callback.append(functie)
		return t

	def navigatie(self):
		try:
			from Navigation import Navigation
			return Navigation
		except Exception:
			return None


FABRICA = _Fabrica()


def _laZap(nav, playref, *rest):
	_cedeaza(_refText(playref), "zap")
	return playref


def _laInregistrare(nav, ref, *rest):
	simulare = False
	try:
		import sys
		simulare = bool(sys._getframe(1).f_locals.get("simulate", False))
	except Exception:
		simulare = False
	if not simulare:
		_cedeaza(_refText(ref), "inregistrare")
	return ref


def _cedeaza(ref, motiv):
	"""Stops sessions on a transponder other than ref (TV or a real recording needs the tuner)."""
	tinta = _transponder(ref)
	for ses in list(_SESIUNI):
		if tinta is None or _transponder(ses.ref) != tinta:
			_jurnal("cedez tunerul (%s): %s" % (motiv, ses.ref))
			ses.opreste()


def _laGrup(nav, grup, liber, inregistrare=False, *rest):
	"""Navigation.grupFaraTuner (0.7.7): none of the alternatives in a group has a tuner, so zap and recording do not
	reach _laZap / _laInregistrare. As there, on the DVB alternatives of the group: _cedeazaGrup. Without
	sessions, alternatives are not even read. No error stops the zap or recording."""
	if not _SESIUNI:
		return
	try:
		tv = None
		if inregistrare:
			try:
				tv = _refText(nav.getCurrentlyPlayingServiceReference())
			except Exception:
				tv = None
		_cedeazaGrup(nav.alternativeDvb(grup), liber, "inregistrare" if inregistrare else "zap", tv)
	except Exception as e:
		_jurnal("grupul de alternative: %r" % (e,))


def _cedeazaGrup(alternative, liber, motiv, tv=None):
	"""Sessions not on the transponder of any alternative are stopped, the newest first, until liber() says an
	alternative has a tuner; for a recording, those on the `tv` transponder remain (they share the tuner with it).
	Without DVB alternatives, nothing stops. -> how many were stopped."""
	tinte = set(t for t in (_transponder(a) for a in alternative or () if str(a).split(":")[0] == "1") if t is not None)
	if not tinte:
		return 0
	raman = set(tinte)
	tp_tv = _transponder(tv) if tv else None
	if tp_tv is not None:
		raman.add(tp_tv)
	n = 0
	for ses in reversed(list(_SESIUNI)):
		if _transponder(ses.ref) in raman:
			continue
		_jurnal("cedez tunerul (%s, grupul de alternative %s): %s" % (motiv, ", ".join(alternative), ses.ref))
		ses.opreste()
		n += 1
		if liber():
			break
	return n


def _listeNavigatie():
	nav = FABRICA.navigatie()
	if nav is None:
		return ()
	# (list, function, at the beginning): at zap and at recording at the beginning; for alternative groups at the end,
	# after DAB+ / DVB-T2 relays and 8001 streams (order from Navigation.grupFaraTuner)
	return ((getattr(nav, "playServiceExtensions", None), _laZap, True),
		(getattr(nav, "recordServiceExtensions", None), _laInregistrare, True),
		(getattr(nav, "grupFaraTuner", None), _laGrup, False))


def _puneExtensiile():
	if _EXTENSII[0]:
		return
	for lista, f, la_inceput in _listeNavigatie():
		if isinstance(lista, list) and f not in lista:
			if la_inceput:
				lista.insert(0, f)
			else:
				lista.append(f)
	_EXTENSII[0] = True


def _scoateExtensiile():
	if not _EXTENSII[0]:
		return
	_EXTENSII[0] = False
	for lista, f, _la_inceput in _listeNavigatie():
		while isinstance(lista, list) and f in lista:
			lista.remove(f)


class _Sesiune(object):
	def __init__(self, request, ref):
		self.r = request
		self.ref = ref
		self.rec = None
		self.ceas = None
		self.ultim = None
		self.asteptat = 0
		self.gata = False

	def _scrie(self, text):
		try:
			self.r.write(text.encode("ascii"))
			return True
		except Exception as e:
			_jurnal("scrierea spre transtreamproxy: %r" % (e,))
			self.opreste()
			return False

	def eroare(self, motiv):
		_jurnal("%s: %s" % (self.ref, motiv))
		if not self.gata:
			self._scrie("-SERVICE ERROR:-%s\n" % motiv)
		self.opreste()
		return False

	def porneste(self):
		try:
			rec = FABRICA.record(self.ref)
		except Exception as e:
			return self.eroare("inregistrarea nu se face (%r)" % (e,))
		if rec is None:
			return self.eroare("referinta necunoscuta")
		self.rec = rec
		cedeaza = getattr(rec, "setYieldsToZap", None)
		if cedeaza is not None:
			try:
				cedeaza(True)
			except Exception as e:
				_jurnal("cedarea la zap: %r" % (e,))
		try:
			rez = rec.prepareStreaming()
		except Exception as e:
			return self.eroare("acordul nu porneste (%r)" % (e,))
		if rez:
			return self.eroare("acordul nu porneste (%s)" % rez)
		try:
			rez = rec.start()
		except Exception as e:
			return self.eroare("inregistrarea nu porneste (%r)" % (e,))
		if rez:
			return self.eroare("inregistrarea nu porneste (%s)" % rez)
		self._ruleaza("sesiune pornita")
		return True

	def preia(self, vechi):
		"""Takes the tune of a session for the same channel that hasn't provided PIDs yet. transtreamproxy waits about 3s for
		the response on a connection; if the tune takes longer, it requests again on a new connection and leaves the old one
		open (it no longer reads it). The tune continues here, without a second recording on the same channel."""
		self.rec, vechi.rec = vechi.rec, None
		self.asteptat = vechi.asteptat
		self._ruleaza("sesiune preluata")    # enters the list before the old one exits (extensions remain).
		vechi.opreste()
		return True

	def _ruleaza(self, nota):
		_SESIUNI.append(self)
		_puneExtensiile()
		try:
			self.r.notifyFinish().addBoth(self._plecat)
		except Exception as e:
			_jurnal("notifyFinish: %r" % (e,))
		self.ceas = FABRICA.ceas(self._sondaj)
		self.ceas.start(SONDAJ_MS, False)
		_jurnal("%s %s" % (nota, self.ref))
		self._sondaj()

	def _eroareRec(self):
		f = getattr(self.rec, "getError", None)
		if f is None:
			return 0
		try:
			e = f()
			if isinstance(e, (tuple, list)):
				e = e[-1]
			return int(e or 0)
		except Exception:
			return 0

	def _sondaj(self):
		if self.gata or self.rec is None:
			return
		eroare = self._eroareRec()
		if eroare:
			self.eroare("tunerul nu se poate folosi (%d)" % eroare)
			return
		try:
			s = self.rec.stream()
			date = s.getStreamingData() if s is not None else None
		except Exception as e:
			date = None
			_jurnal("getStreamingData: %r" % (e,))
		rand = randul(date)
		if rand is not None:
			if rand != self.ultim:
				self.ultim = rand
				self._scrie(rand)
			return
		if self.ultim is None:
			self.asteptat += SONDAJ_MS
			if self.asteptat >= PORNIRE_MAX_MS:
				self.eroare("canalul nu porneste (fara semnal sau tuner ocupat)")

	def _plecat(self, *_):
		if not self.gata:
			_jurnal("transtreamproxy a inchis legatura %s" % self.ref)
		self.opreste(finish=False)

	def opreste(self, finish=True):
		if self.gata:
			return
		self.gata = True
		if self.ceas is not None:
			try:
				self.ceas.stop()
			except Exception:
				pass
			self.ceas = None
		rec, self.rec = self.rec, None
		if rec is not None:
			try:
				rec.stop()
			except Exception as e:
				_jurnal("oprirea inregistrarii: %r" % (e,))
		while self in _SESIUNI:
			_SESIUNI.remove(self)
		if not _SESIUNI:
			_scoateExtensiile()
		if finish:
			try:
				self.r.finish()
			except Exception:
				pass


def h_stream(c):
	"""Route /web/stream (RUTE_WEB from aplicatii_web)."""
	request = c.r
	ref = refCurata(c.arg("StreamService", "", 200))
	request.setResponseCode(200)
	request.setHeader(b"content-type", b"text/plain; charset=utf-8")
	request.setHeader(b"cache-control", b"no-store")
	if ref is None:
		return b"-SERVICE ERROR:-referinta gresita\n"
	if request.method == b"HEAD":
		return b""
	vechi = next((s for s in _SESIUNI if s.ref == ref and s.ultim is None and s.rec is not None), None)
	if vechi is not None:
		_Sesiune(request, ref).preia(vechi)
		return c.NOT_DONE_YET
	if len(_SESIUNI) >= SESIUNI_MAX:
		return b"-SERVICE ERROR:-prea multe transcodari deodata\n"
	_Sesiune(request, ref).porneste()     # a startup error is written and the request is closed.
	return c.NOT_DONE_YET
