# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-BRAND: skin HDSatelit, Monea Software for HD Satelit, 2026
# Skin converter HDSatelit (hdsatelit.com) for values that change over time: signal,
# quality, BER, tuner, DVB-T2 / DAB layer. Source:
# session.CurrentService. Put only on the technical page (SecondInfoBar).
#
# The timer runs ONLY while the widget is visible (started in doSuspend(0), stopped
# in doSuspend(1) and in destroy). The board is read once every 0,5 s for
# all widgets together, not separately for each.
from __future__ import absolute_import

from time import monotonic

from Components.Converter.Converter import Converter
from Components.Converter.Poll import Poll
from Components.Element import cached

try:
	from enigma import iPlayableService
except Exception:
	iPlayableService = None

try:
	from Components.Converter import HdsCommon as C
except Exception as _e:
	C = None
	print("[HdsSignal] HdsCommon lipseste: %s" % _e)


def _events():
	evs = set()
	for name in ("evStart", "evEnd", "evUpdatedInfo", "evTunedIn"):
		try:
			ev = getattr(iPlayableService, name, None)
		except Exception:
			ev = None
		if ev is not None:
			evs.add(ev)
	return evs


_EVENTS = _events()
_EV_START = getattr(iPlayableService, "evStart", None) if iPlayableService is not None else None
_EV_EPG = getattr(iPlayableService, "evUpdatedEventInfo", None) if iPlayableService is not None else None

# name -> (method, is boolean, interval ms)
TYPES = {
	"Signal": ("_signal", False, 1000),
	"Quality": ("_quality", False, 1000),
	"Ber": ("_ber", False, 1000),
	"Tuner": ("_tuner", False, 1000),
	"Locked": ("_locked", True, 1000),
	"NoLock": ("_no_lock", True, 1000),
	# "No signal" text only when NoLock is true, otherwise empty (video window in channel list)
	"NoLockText": ("_no_lock_text", False, 1000),
	"SignalGood": ("_signal_good", True, 1000),
	"SignalWarn": ("_signal_warn", True, 1000),
	"SignalBad": ("_signal_bad", True, 1000),
	"QualityGood": ("_quality_good", True, 1000),
	"QualityWarn": ("_quality_warn", True, 1000),
	"QualityBad": ("_quality_bad", True, 1000),
	"HasLayer": ("_has_layer", True, 2000),
	"LayerIsT2mi": ("_layer_t2mi", True, 2000),
	"LayerIsDab": ("_layer_dab", True, 2000),
	"LayerTitle": ("_layer_title", False, 2000),
	"LayerLine": ("_layer_line", False, 2000),
	# page rotation: placed only once on screen (widget without text); value = active page
	"PageTick": ("_page_tick", False, 500),
	# honest signal: dB only on tuners with real values, otherwise raw SNR % from driver
	"SnrHonest": ("_snr_honest", False, 1000),
	"SnrLabel": ("_snr_label", False, 1000),
	"SnrIsDb": ("_snr_is_db", True, 1000),
	# 0.7.5 (LCF, baderwabas): SNR in dB on the first bar. SnrDb: only the dB value, empty when the tuner does not provide real dB
	# (Pro theme, next to percentages); QualityDb: dB when the tuner provides it, otherwise Quality text, the value (bar) remains
	# Quality's (Classic theme, in place of percentages, where the technical row no longer fits)
	"SnrDb": ("_snr_db", False, 1000),
	"QualityDb": ("_quality_db", False, 1000),
	"TunerState": ("_tuner_state", False, 1000),
	# motor: position from settings and movement (only when the tuner has a motor)
	"RotorPosition": ("_rotor_position", False, 1000),
	"RotorMoving": ("_rotor_moving", True, 1000),
	# receiver: small files from /proc, read rarely and only while the widget is visible
	"CpuLoad": ("_cpu_load", False, 2000),
	"MemFree": ("_mem_free", False, 5000),
	"Temperature": ("_temperature", False, 2000),
	"Uptime": ("_uptime", False, 30000),
	"StreamClients": ("_stream_clients", False, 5000),
	# 0.8.0 (FX1, tamiciav7): "CPU 23% · RAM 61% · 52 °C" in the channel bar, only with "Processor, memory and
	# temperature in the channel bar" (config.usage.hds_bara_sistem); read only while the bar is visible
	"SysBar": ("_sys_bar", False, 2000),
	"SysBarVideo": ("_sys_bar_video", False, 2000),
	# SysBarOn = row is enabled from menu (its background in Pro theme, like EcmLineOn); selection only, no reads
	"SysBarOn": ("_sys_bar_on", True, 2000),
	"SysCpu": ("_sys_cpu", False, 2000),
	"SysMem": ("_sys_mem", False, 2000),
	"SysTemp": ("_sys_temp", False, 2000),
	# processor (cpufreq, read-only) and network (default route; Internet via a separate thread probe)
	"CpuFreq": ("_cpu_freq", False, 2000),
	# page 6, processor column: mode and ceiling, voltage, time on each frequency (Components/HdsProcesor, only
	# on HDSatelit image: one reading cached for 2 s, same for Processor screen and web; empty elsewhere)
	"CpuMod": ("_cpu_mod", False, 2000),
	"CpuVolt": ("_cpu_volt", False, 2000),
	"CpuTrepte": ("_cpu_trepte", False, 2000),
	"NetIp": ("_net_ip", False, 5000),
	"NetLink": ("_net_link", False, 5000),
	"NetInternet": ("_net_internet", False, 5000),
	# page 4: scrollable CAID list (CaSys,<n>,<visible rows>), currently decrypted system in box (CaSysAct
	# / CaSysOn), CaIds, CaCount; EcmRow,<n> = what the CAM says (HdsCommon.ecm_rows), without reader and without
	# addresses.
	# At clock, because a new ECM does not send any service event.
	"CaSys": ("_ca_sys", False, 2000),
	"CaSysAct": ("_ca_sys_act", False, 2000),
	"CaSysOn": ("_ca_sys_on", True, 2000),
	"CaIds": ("_ca_ids", False, 2000),
	"CaCount": ("_ca_count", False, 2000),
	"EcmRow": ("_ecm_row", False, 2000),
	# bottom bar: system currently decrypting, in a box (AccessBox / AccessBoxOn); others as text (AccessRest,Box
	# while in box; AccessRest,NoBox = all access when nothing is currently decrypted)
	"AccessBox": ("_access_box", False, 2000),
	"AccessBadge": ("_access_badge", False, 2000),
	"AccessBoxOn": ("_access_box_on", True, 2000),
	"AccessRest": ("_access_rest", False, 2000),
	# channel bar: ECM row (HdsCommon.ecm_line: system, CAID, ECM time, protocol), only with "ECM information in
	# channel bar" selection and while the CAM is decrypting the channel; EcmLineOn = row has text (its background)
	"EcmLine": ("_ecm_line", False, 2000),
	"EcmLineOn": ("_ecm_line_on", True, 2000),
	# second bar, page 1: bitrate measured on DVB (HdsCommon.debit_text; "Bitrate in second bar"): Debit =
	# video and audio, Debit,Label[,Upper] = label only next to a value, Debit,Stat = video min, max and
	# average. At 1 s clock: demux counter stops itself after 5 s without queries
	"Debit": ("_debit", False, 1000),
	# page 5: short row in the band after a recording set from the bar
	"EpgNote": ("_epg_note", False, 1000),
}

# 96 px badge uses stable names from table, independent of
# interface language and compact ECM line option.
_BADGE_NAMES = {
	"Seca Mediaguard": "SECA", "Viaccess": "VIA", "Irdeto": "IRD", "NDS VideoGuard": "NDS",
	"Nagravision": "NAGRA", "CryptoWorks": "CRW", "CryptoWorks China": "CRW", "PowerVu": "PWV",
	"BetaCrypt": "BETA", "BISS-CA": "BISS", "DigiCipher": "DIGI", "Tongfang": "TGF",
	"DRE-Crypt": "DRE", "DRE-Crypt 3": "DRE3", "BulCrypt": "BUL", "Panaccess": "PAN",
	"Verimatrix": "VMX", "Cryptoguard": "CGD", "CI Plus": "CI+", "Widevine": "WDV",
	"Latens": "LAT", "Sumavision": "SUMA", "Griffin": "GRIF", "Tandberg": "TAND",
	"TV/Com": "TVCOM", "Crypton": "CPTN",
}


def _badge_name(caid):
	name = C.caid_name(caid)
	if not name:
		return "%04X" % caid
	return _BADGE_NAMES.get(name) or name.split()[0][:5].upper()


# types that can show the reader label (HdsCommon.ecm_sursa)
ECM_CITITOR = ("_ecm_row", "_ecm_line", "_ecm_line_on")

GOOD = 55
WARN = 30
EMPTY = ("", False, 0)

# CpuLoad: percentage is the difference of two reads from /proc/stat. First read is done when the screen is built. On first
# display, without a fresh difference, HdsCommon.cpu_load gives the processor guard measurement (HDSatelit image); without
# it, until the box has not yet shown a percentage, the new read is done after only CPU_PAS_SCURT_S from the previous one,
# and the next poll comes after CPU_SONDAJ_SCURT_MS (at most CPU_SONDAJE_SCURTE times), not after 2 s.
CPU_PAS_SCURT_S = 0.2
CPU_SONDAJ_SCURT_MS = 250
CPU_SONDAJE_SCURTE = 3

_layer_memo = {"t": -1000.0, "ref": None, "val": None}
_eveniment_citire = [None]



class HdsSignal(Poll, Converter):
	def __init__(self, arg):
		Converter.__init__(self, arg)
		Poll.__init__(self)
		self._fn = None
		self._isbool = False
		self._interval = 1000
		self._val = None
		self._opts = ()
		self._page = 0
		self._filters = ()
		self._fok = None
		self._ctx = None
		self._citire = None
		self._calcul = False
		self._what = None
		self._cpu_gol = True
		self._cpu_scurte = 0
		self._fara_cititor = False
		self._lipsa_ref = None
		self._lipsa_din = None
		try:
			parts = [p.strip() for p in str(arg or "").split(",")]
			name = parts[0]
			self._opts = tuple(parts[1:])
			spec = TYPES.get(name)
			if spec is None:
				print("[HdsSignal] tip necunoscut: %r" % (arg,))
			else:
				self._fn, self._isbool, self._interval = spec
			if C is not None:
				C.refresh_lang()
				# P<n>: empty and no reads while page n is not visible; OnS/OnC/OnT/OnDvb/OnIp: only for that reception type
				self._page, self._filters = C.parse_page_filters(self._opts)
				if self._page:
					C.page_subscribe(self, self._page)
				if name == "CaSys" and len(self._opts) > 1:
					C.ca_visible(self._opts[1])
				# reader label (Show hops and reader): redrawn on the spot before a capture
				if self._fn in ECM_CITITOR and hasattr(C, "ecm_inregistreaza"):
					C.ecm_inregistreaza(self)
				if name == "CpuLoad":
					# first read while screen is being made: upon showing there is already one to calculate the difference
					C.cpu_sample()
			# interval only; timer starts when the widget is visible
			self.poll_interval = self._interval
		except Exception as e:
			self._fn = None
			if C is not None:
				C.log_once("HdsSignal init", e)

	# ------------------------------------------------------------ link with enigma2

	def _hidden_page(self):
		"""Its page is not visible: another page active or the page screen hidden (HdsCommon.page_hidden)."""
		page = self._page
		if not page or C is None:
			return False
		# VIT2112A: read directly, as in HdsInfo._pagina_ascunsa
		try:
			pages = C._pages
		except AttributeError:
			ascunsa = getattr(C, "page_hidden", None)
			return ascunsa(page) if ascunsa is not None else C.page_active() != page
		return not pages["shown"] or pages["active"] != page

	def doSuspend(self, suspended):
		try:
			if suspended:
				self.poll_enabled = False
				if self._fn == "_page_tick" and C is not None:
					C.page_stop()
				if self._fn in ECM_CITITOR:
					# hidden screen does not keep the reader label in the widget (a hidden screen can be read or captured)
					self._fara_cititor = True
					self._val = None
					Converter.changed(self, (self.CHANGED_POLL,))
			elif self._fn is not None:
				self._fara_cititor = False
				self._val = None
				self._what = None
				self._fok = None
				self._ctx = None
				self._cpu_gol = True
				self._cpu_scurte = 0
				self.poll_enabled = True
				if self._fn == "_page_tick":
					if C is not None:
						C.cpu_sample()
						C.page_start(C.Reader(self.source, None))
					return
				if self._hidden_page():
					return
				Converter.changed(self, (self.CHANGED_POLL,))
		except Exception as e:
			if C is not None:
				C.log_once("doSuspend", e)

	def changed(self, what):
		try:
			kind = what[0]
			if self._fn == "_page_tick":
				self._page_events(kind, what)
				return
			if kind == self.CHANGED_SPECIFIC:
				# The upstream video converter already filters its own service events.
				if what[1] not in _EVENTS and self._fn != "_sys_bar_video":
					return
				if C is not None and _eveniment_citire[0] is not what:
					from Components.Converter.HdsInfo import invalideazaCitiriPagina
					invalideazaCitiriPagina(what)
					_layer_memo.update(t=-1000.0, ref=None, val=None)
					_eveniment_citire[0] = what
					if what[1] == _EV_START:
						# once for the event, not for each of the ~80 converters
						C.refresh_lang()
				if what[1] == _EV_START:
					self._lipsa_ref = None
					self._lipsa_din = None
				self._fok = None
				self._ctx = None
			self._what = what if kind == self.CHANGED_SPECIFIC else None
			self._val = None
			if self._page and self._hidden_page():
				return  # its page is not visible: exits before any tuner read
			Converter.changed(self, what)
		except Exception as e:
			if C is not None:
				C.log_once("HdsSignal changed", e)

	def _page_events(self, kind, what):
		"""PageTick: on tick moves page when its turn comes; on zap restarts from page 1; on new EPG rebuilds list."""
		if C is None or self.suspended:
			return
		if kind == self.CHANGED_POLL:
			C.page_tick(C.Reader(self.source, None))
		elif kind == self.CHANGED_SPECIFIC:
			ev = what[1]
			if ev == _EV_START:
				C.page_start(C.Reader(self.source, None))
			elif ev in _EVENTS or (ev is not None and ev == _EV_EPG):
				if ev == _EV_EPG:
					# guide list is re-read before deciding valid pages (HdsInfo converters can receive the
					# same event after PageTick)
					C.epg_changed(what)
				C.page_tick(C.Reader(self.source, what), True)

	def _on_page(self):
		"""Called by HdsCommon.page_set when this converter's page enters or leaves the screen."""
		try:
			vechi = self._val
			self._val = None
			self._what = None
			self._fok = None
			self._ctx = None
			if self._fn == "_cpu_load":
				# page enters: percentage requested again with short step; page exits: polling back to its interval
				self._cpu_gol = True
				self._cpu_scurte = 0
				if self._hidden_page():
					self._sondaj(self._interval)
			if vechi is not None and self._get() == vechi:
				return
			Converter.changed(self, (self.CHANGED_ALL,))
		except Exception as e:
			if C is not None:
				C.log_once("page", e)

	def _on_refresh(self, what):
		"""Common data as HdsInfo after track selection or refresh."""
		self._what = what
		self._fok = None
		self._ctx = None
		self._val = None
		Converter.changed(self, (self.CHANGED_ALL,))

	def _get(self):
		v = self._val
		if v is not None:
			return v
		v = EMPTY
		try:
			self._calcul = True
			if C is not None and self._fn is not None and not self._hidden_page():
				if self._filters and self._fok is None:
					self._fok = C.filter_ok(self._reader(), self._filters)
				res = getattr(self, self._fn)() if (self._fok or not self._filters) else None
				if self._isbool:
					v = ("", bool(res), 0)
				elif isinstance(res, tuple):
					t = C.u(res[0])
					v = (C.out(C.ltr(t)), bool(t), int(res[1]))
				else:
					t = C.u(res)
					v = (C.out(C.ltr(t)), bool(t), 0)
		except Exception as e:
			v = EMPTY
			if C is not None:
				C.log_once(self._fn or "HdsSignal", e)
		finally:
			# Reader can hold the native service only while this field is calculated.
			self._citire = None
			self._calcul = False
		self._val = v
		return v

	@cached
	def getText(self):
		try:
			return self._get()[0]
		except Exception:
			return ""

	@cached
	def getBoolean(self):
		try:
			return self._get()[1]
		except Exception:
			return False

	@cached
	def getValue(self):
		try:
			return self._get()[2]
		except Exception:
			return 0

	text = property(getText)
	boolean = property(getBoolean)
	value = property(getValue)
	range = 100

	def destroy(self):
		try:
			self.poll_enabled = False
		except Exception:
			pass
		try:
			if C is not None:
				C.page_unsubscribe(self)
				if self._fn == "_page_tick":
					C.page_stop()
		except Exception:
			pass
		try:
			Poll.destroy(self)
		except Exception:
			pass
		try:
			self._val = None
			Converter.destroy(self)
		except Exception:
			pass

	# ------------------------------------------------------------ readings

	def _service_ref(self):
		r = self._reader()
		return r.service(), r.sref()

	def _status(self, chei=None):
		# keys: only what the converter shows (on Vu+ each value is an I2C read, see HdsCommon.frontend_status)
		service, sref = self._service_ref()
		if service is None:
			return None, sref
		return C.frontend_status(service, sref, chei), sref

	def _pct(self, key):
		# on a DAB+ station / DVB-T2 program via relay frontend_status gives the tuner holding the carrier (receptie.json), and
		# without data None: bar remains empty, not "0%"
		st, sref = self._status((key,))
		if st:
			return C.percent16(st.get(key))
		return None

	def _iptv(self):
		return C.iptv_flux(self._reader())

	def _signal(self):
		f = self._iptv()
		if f is not None:
			# server response time, in place of signal: bar full up to 100 ms, empty at one second
			ms = f.get("raspuns_ms")
			if ms is None:
				return (u"-", 0)
			return (u"%d ms" % ms, max(5, min(100, 110 - ms // 10)))
		p = self._pct("power")
		return (u"%d%%" % p, p) if p is not None else (u"", 0)

	def _quality(self):
		f = self._iptv()
		if f is not None:
			# speed, in place of quality; bar shows buffer status (full from 5 seconds)
			s = f.get("tampon_s")
			return (C.debit_flux(f) or u"-", min(100, int(s * 20)) if s is not None else int(f.get("buffer_pct", 0)))
		p = self._pct("quality")
		return (u"%d%%" % p, p) if p is not None else (u"", 0)

	def _ber(self):
		f = self._iptv()
		if f is not None:
			return (C.tampon_flux(f), 0)
		st, sref = self._status(("ber",))
		b = C.ival(st or {}, "ber")
		if b < 0 or not st:
			return (u"", 0)
		return (u"%d" % b, min(b, 100))

	def _tuner(self):
		st, sref = self._status(("number",))
		n = C.ival(st or {}, "number")
		return C.tuner_name(n) if n >= 0 else u""

	def _locked(self):
		st, sref = self._status(("lock",))
		return C.ival(st or {}, "lock") == 1

	def _no_lock(self):
		st, sref = self._status(("lock",))
		if not st or C.ival(st, "lock") != 0:
			self._lipsa_ref = sref
			self._lipsa_din = None
			return False
		acum = monotonic()
		if self._lipsa_ref != sref or self._lipsa_din is None:
			self._lipsa_ref = sref
			self._lipsa_din = acum
		# Tuner has time to tune after channel change.
		return acum - self._lipsa_din >= 1.5

	def _no_lock_text(self):
		return C.tr("no_lock") if self._no_lock() else u""

	def _level(self, key, lo, hi):
		p = self._pct(key)
		return p is not None and lo <= p < hi

	def _signal_good(self):
		return self._level("power", GOOD, 101)

	def _signal_warn(self):
		return self._level("power", WARN, GOOD)

	def _signal_bad(self):
		return self._level("power", 0, WARN)

	def _quality_good(self):
		return self._level("quality", GOOD, 101)

	def _quality_warn(self):
		return self._level("quality", WARN, GOOD)

	def _quality_bad(self):
		return self._level("quality", 0, WARN)

	# ------------------------------------------------------------ DVB-T2 / DAB layer

	def _layer(self):
		service, sref = self._service_ref()
		if service is None or not sref:
			return None
		now = C._now()
		if _layer_memo["ref"] == sref and 0.0 <= now - _layer_memo["t"] < 1.0:
			return _layer_memo["val"]
		val = None
		try:
			val = layer_info(self._reader())
		except Exception as e:
			C.log_once("layer", e)
			val = None
		_layer_memo["t"] = now
		_layer_memo["ref"] = sref
		_layer_memo["val"] = val
		return val

	def _has_layer(self):
		return bool(self._layer())

	def _layer_t2mi(self):
		l = self._layer()
		return bool(l) and l["kind"] == "t2mi"

	def _layer_dab(self):
		l = self._layer()
		return bool(l) and l["kind"] == "dab"

	def _layer_title(self):
		l = self._layer()
		return l["title"] if l else u""

	def _layer_line(self):
		l = self._layer()
		return l["line"] if l else u""

	# ------------------------------------------------------------ pagini

	def _page_tick(self):
		return (u"", C.page_active())

	# ------------------------------------------------------------ honest signal

	def _kind(self):
		"""(reception type from transponder, tuner, orbital position), held until next service event."""
		if self._ctx is None:
			r = self._reader()
			if r.info() is None:
				self._ctx = ("", -1, -1)
			else:
				tp, kk = C.reader_etp(r)
				self._ctx = (kk, C.fe_number(r), C.ival(tp, "orbital_position") if kk == "s" else -1)
		return self._ctx

	def _snr(self):
		service, sref = self._service_ref()
		if service is None:
			return None, None
		snr = C.frontend_snr(service, sref)
		return snr, C.snr_db_honest(snr, self._kind()[0])

	def _snr_honest(self):
		f = self._iptv()
		if f is not None:
			return (C.tampon_flux(f) or u"-", 0)
		snr, db = self._snr()
		if db is not None:
			return (C.fmt_dec(db, 1) + u" dB", min(100, int(db)))
		raw = C.snr_raw_pct(snr) if snr else None
		if raw is None:
			return (u"", 0)
		return (u"%d%%" % raw, raw)

	def _snr_label(self):
		if self._iptv() is not None:
			t = _("Tampon")
			return C.upper(t) if "Upper" in self._opts else t
		snr, db = self._snr()
		if db is not None:
			t = C.tr("snr")
		elif snr and C.snr_raw_pct(snr) is not None:
			t = C.tr("snr_raw")
		else:
			return u""
		return C.upper(t) if "Upper" in self._opts else t

	def _snr_is_db(self):
		return self._snr()[1] is not None

	def _snr_db(self):
		"""SNR in dB (e.g., 12.4 dB) only when tuner gives a true value (C.snr_db_honest); otherwise empty, not percentages: percentages
		are already in QUALITY, next to it. Empty also when the user chose percentages (0.7.7, SRF: C.semnal_in_db)."""
		if not C.semnal_in_db() or self._iptv() is not None:
			return (u"", 0)
		db = self._snr()[1]
		if db is None:
			return (u"", 0)
		return (C.fmt_dec(db, 1) + u" dB", min(100, int(db)))

	def _quality_db(self):
		"""Value next to QUALITY: SNR in dB when tuner gives a true value, otherwise percentages (and speed for
		internet channels), like Quality; numerical value remains Quality's. With percentages chosen (0.7.7, SRF:
		C.semnal_in_db) it remains Quality, as before LCF."""
		q = self._quality()
		if self._iptv() is not None or not C.semnal_in_db():
			return q
		db = self._snr()[1]
		if db is None:
			return q
		return (C.fmt_dec(db, 1) + u" dB", q[1])

	def _tuner_state(self):
		service, sref = self._service_ref()
		if service is None:
			return u""
		key = C.TUNER_STATES.get(C.tuner_state(service, sref))
		return C.tr(key) if key else u""

	# ------------------------------------------------------------ motor

	def _rotor(self):
		kk, n, pos = self._kind()
		if kk != "s" or n < 0 or not C.has_rotor(n, pos):
			return None
		cur, moving = C.rotor_position()
		return cur, moving, pos

	def _rotor_position(self):
		"""Where the antenna is: satellite and, with USALS on HDSatelit image, motor angle. When settings lack the last position,
		but the tuner has signal on the requested satellite, the antenna is there."""
		x = self._rotor()
		if x is None:
			return u""
		cur, moving, target = x
		if moving and target >= 0:
			return C.tr("rotor_to").replace(u"{0}", C.orbital(target))
		if cur < 0 and target >= 0 and self._locked():
			cur = target
		if cur < 0:
			return C.tr("unknown")
		return C.join([C.sat_full(cur), C.usals_angle_text(self._kind()[1], cur)])

	def _rotor_moving(self):
		x = self._rotor()
		return x is not None and x[1]

	# ------------------------------------------------------------ receptor

	def _sondaj(self, ms):
		if self.poll_interval != ms:
			self.poll_interval = ms

	def _cpu_load(self):
		v = C.cpu_load(CPU_PAS_SCURT_S if self._cpu_gol else C.CPU_PAS_S)
		if v is not None:
			self._cpu_gol = False
			self._sondaj(self._interval)
			return (u"%d%%" % v, v)
		if self._cpu_gol and self._cpu_scurte < CPU_SONDAJE_SCURTE:
			self._cpu_scurte += 1
			self._sondaj(CPU_SONDAJ_SCURT_MS)
		else:
			self._sondaj(self._interval)
		return (u"", 0)

	def _mem_free(self):
		m = C.mem_free()
		if not m:
			return (u"", 0)
		free, total = m
		return (u"%d / %d MB" % (free, total), max(0, min(100, free * 100 // max(total, 1))))

	def _temperature(self):
		# fresh from HdsProcesor (2 s read) where it exists; otherwise sensor read by HdsCommon (cached 20 s)
		t = C.procesor_temperatura()
		if t is None:
			t = C.temperature()
		if t is None:
			return u"", 0
		return (u"%d" if "Number" in self._opts else u"%d °C") % t, min(100, t)

	def _sys_bar(self):
		"""Processor load, used memory and temperature on one line, each part only when it can be read."""
		if not C.optiune_usage("hds_bara_sistem", False) or C.optiune_usage("hds_bara_sistem_compact", False):
			return (u"", 0)
		parti = []
		cpu = self._cpu_load()[0]
		if cpu:
			parti.append(u"CPU " + cpu)
		m = C.mem_free()
		if m and m[1] > 0:
			parti.append(u"RAM %d%%" % max(0, min(100, 100 - m[0] * 100 // m[1])))
		t = self._temperature()[0]
		if t:
			parti.append(t)
		return (C.join(parti), 0)

	def _sys_bar_video(self):
		# Keep the Pro footer independent of the optional system readings.
		system, value = self._sys_bar()
		if C.optiune_usage("hds_rezolutie_intreaga", False):
			system = C.join([system, self.source.text])
		return system, value

	def _sys_bar_on(self):
		return C.optiune_usage("hds_bara_sistem", False) and not C.optiune_usage("hds_bara_sistem_compact", False)

	def _sys_compact(self):
		return C.optiune_usage("hds_bara_sistem", False) and C.optiune_usage("hds_bara_sistem_compact", False)

	def _sys_cpu(self):
		return self._cpu_load() if self._sys_compact() else (u"", 0)

	def _sys_mem(self):
		if not self._sys_compact():
			return (u"", 0)
		m = C.mem_free()
		if not m or m[1] <= 0:
			return (u"", 0)
		p = max(0, min(100, 100 - m[0] * 100 // m[1]))
		return (u"%d%%" % p, p)

	def _sys_temp(self):
		return self._temperature() if self._sys_compact() else (u"", 0)

	def _uptime(self):
		return C.uptime_text(C.uptime_seconds())

	def _stream_clients(self):
		n = C.stream_clients()
		return (u"%d" % n, min(100, n)) if n is not None else (u"", 0)

	def _cpu_freq(self):
		return C.cpu_freq_text()

	def _cpu_mod(self):
		return C.procesor_camp("setata")

	def _cpu_volt(self):
		return C.procesor_camp("tensiune")

	def _cpu_trepte(self):
		return C.procesor_camp("trepte")

	def _net_ip(self):
		if "Local" in self._opts:
			if not self.poll_enabled:
				return ""
			from Components.HdsStareRetea import ipv4_locala
			ip = ipv4_locala()
			return "IP  " + ip if ip else ""
		iface, ip, wifi = C.net_default()
		return ip if iface else C.tr("net_none")

	def _net_link(self):
		return C.net_link_text()

	def _net_internet(self):
		return C.net_internet_text()

	# ------------------------------------------------------------ page 4 and bottom bar: access, CAM

	def _reader(self):
		"""One reader per calculation; Python values are common only to the same GUI turn."""
		r = self._citire
		if r is None:
			from Components.Converter.HdsInfo import cititorPagina
			r = cititorPagina(self.source, self._what)
			if self._calcul:
				self._citire = r
		return r

	def _row_n(self):
		try:
			return int(self._opts[0])
		except Exception:
			return 0

	def _ca_entry(self):
		n = self._row_n()
		if n <= 0:
			return None, None
		r = self._reader()
		return r, C.ca_entry(r, n)

	def _ca_name(self, caid):
		return C.caid_name(caid) or (u"0x%04X" % caid)

	def _ca_sys(self):
		r, e = self._ca_entry()
		if e is None or e[0] == C.ecm_active(r):
			return u""
		return self._ca_name(e[0])

	def _ca_sys_act(self):
		r, e = self._ca_entry()
		if e is None or e[0] != C.ecm_active(r):
			return u""
		return C.ecm_display_name(e[0])

	def _ca_sys_on(self):
		r, e = self._ca_entry()
		return e is not None and e[0] == C.ecm_active(r)

	def _ca_ids(self):
		r, e = self._ca_entry()
		return C.ca_ids_text(e) if e is not None else u""

	def _ca_count(self):
		return C.ca_count_text(self._reader())

	def _ecm_row(self):
		n = self._row_n()
		if n <= 0:
			return u""
		rows = C.ecm_rows(self._reader(), not self._fara_cititor)
		return rows[n - 1] if n <= len(rows) else u""

	def _access_box(self):
		return C.active_system_short(self._reader())

	def _access_badge(self):
		r = self._reader()
		# Same condition as IsCrypted background. FTA has its own label.
		if r.kind() not in C.DVB_KINDS_ALL or r.acces() != "criptat":
			return ""
		active = C.ecm_active(r)
		if active > 0:
			return _badge_name(active)
		# Without valid response, we show channel systems in their order.
		# Multiple CAIDs of the same system occupy a single slot.
		names = []
		for caid in C._service_caids(r):
			name = _badge_name(caid)
			if name not in names:
				names.append(name)
				if len(names) == 2:
					break
		if not names:
			return C.tr("flag_crypt")
		text = "/".join(names)
		return text if len(text) <= 7 else names[0] + "+"

	def _access_box_on(self):
		return bool(C.active_system_short(self._reader()))

	def _access_rest(self):
		r = self._reader()
		act = C.ecm_active(r)
		if "Box" in self._opts:
			# next to the box space is small: Max<n> = at most n letters (skin measures them on its font); systems that don't
			# fit are skipped, full list is on the access page
			n = 0
			for o in self._opts:
				if o.startswith("Max") and o[3:].isdigit():
					n = int(o[3:])
			return C.access_short(r, act, n) if act > 0 else u""
		if "NoBox" in self._opts:
			return u"" if act > 0 else C.access_short(r)
		return C.access_short(r, act)

	def _semnal_bara(self):
		"""0.8.0 DBB0 (dorinelu, forum 795, Vu+ Solo4K): "dB and BER in channel bar" (config.usage.hds_db_ber_bara, No by
		default): SNR in dB (when tuner provides it) and BER, like on Reception and signal page, at the end of the ECM row
		in the channel bar; empty with No, on channels without tuner or without reading. Same tuner read as page."""
		if not C.optiune_usage("hds_db_ber_bara", False):
			return u""
		# only with tuner locked on signal: on a played recording or without signal BER would be a false 0
		st, sref = self._status(("ber", "lock"))
		if not st or C.ival(st, "lock") != 1:
			return u""
		ber = C.ival(st, "ber")
		if ber < 0:
			return u""
		db = self._snr_db()[0]
		return C.join([db, u"BER %d" % ber])

	def _ecm_line(self):
		"""The lower row uses the same visibility and capture policy as the standard row."""
		from Components.HdsEcmTema import compact, randBara
		scurt = "Full" in getattr(self, "_opts", ())
		semnal = "" if scurt else self._semnal_bara()
		cititor = not semnal and not self._fara_cititor
		if scurt or compact():
			text = C.ecm_line(self._reader(), cititor, campuri=True, scurt=scurt)
			if scurt:
				return C.join(text)
		else:
			text = C.ecm_line(self._reader(), cititor)
		return randBara(self, text, semnal)

	def _ecm_line_on(self):
		return bool(self._ecm_line())

	def _ecm_reimprospateaza(self):
		"""Called by HdsCommon when reader label is hidden (a capture follows): new text now, even on a hidden
		screen."""
		self._val = None
		Converter.changed(self, (self.CHANGED_POLL,))

	def _debit(self):
		fel = u"Label" if "Label" in self._opts else (u"Stat" if "Stat" in self._opts else u"")
		_service, sref = self._service_ref()
		t = C.debit_text(self._reader(), sref, fel)
		return C.upper(t) if (t and "Upper" in self._opts) else t

	# ------------------------------------------------------------ page 5: short row in band

	def _epg_note(self):
		t = C.epg_note()
		if t:
			self._note_on = True
		elif getattr(self, "_note_on", False):
			# row expired: colored key texts (HdsInfo EpgKey) are written again
			self._note_on = False
			C.page_refresh(C.EPG_PAGE)
		return t


def _hex_or(v):
	v = C.u(v).strip()
	if not v:
		return u""
	try:
		return u"%X" % int(v, 0) if v.lower().startswith(u"0x") else v.upper()
	except Exception:
		return v.upper()


def layer_info(r):
	"""{'kind': 't2mi'|'dab', 'title': u'', 'line': u''} or None."""
	if r.info() is None:
		return None
	d = r.rj() or {}
	if r.is_dab():
		dab = C.rj_dict(d, "dab")
		tip = C.u(d.get("tip")).upper()
		codec_tag = r.gets("sTagCodec").upper()
		name = u"DAB" if (tip == u"DAB" or (codec_tag.startswith(u"DAB ") and not codec_tag.startswith(u"DAB+"))) else u"DAB+"
		ens = C.u(dab.get("ansamblu")) or r.gets("sDABEnsembleLabel")
		title = C.tr("layer_dab").replace(u"{0}", name)
		if ens:
			title += u": " + ens
		eid = _hex_or(dab.get("eid"))
		post = C.u(dab.get("post"))
		sid = _hex_or(dab.get("sid"))
		if not sid:
			up = r.ref()["urlpath"]
			if up:
				sid = _hex_or(up[-1])
		codec = C.u(dab.get("codec"))
		kbit = C.ival(dab, "kbit")
		pid = C.ival(C.rj_dict(d, "purtator"), "pid")
		parts = []
		if ens or eid:
			parts.append(C.join([C.upper(C.tr("ensemble")), ens, (u"(EId %s)" % eid) if eid else u""], u" "))
		if post or sid:
			parts.append(C.join([C.upper(C.tr("service")), post, (u"(SId %s)" % sid) if sid else u""], u" "))
		parts.append(C.join([codec, (u"%d kbit/s" % kbit) if kbit > 0 else u""], u" "))
		parts.append(C.u(dab.get("transport")))
		if pid >= 0:
			parts.append(u"PID %d" % pid)
		return {"kind": "dab", "title": title, "line": C.join(parts)}
	if r.is_t2mi():
		t2 = C.rj_dict(d, "t2")
		tp = r.tp() if r.kind() == "s" else r.carrier_tp()
		pid = C.ival(t2, "t2mi_pid")
		if pid < 0:
			pid = C.ival(tp, "t2mi_pid")
		plp = C.ival(t2, "plp_id")
		if plp < 0:
			plp = C.ival(tp, "t2mi_plp_id")
		net = C.u(t2.get("retea") or d.get("retea"))
		title = C.tr("layer_t2mi")
		if net:
			title += u": " + net
		guard = C.TER_GUARD.get(C.ival(t2, "guard_interval"), u"")
		radio = C.join([
			C.TER_TMODE.get(C.ival(t2, "transmission_mode"), u""),
			C.TER_CONST.get(C.ival(t2, "constellation"), u""),
			C.TER_RATE.get(C.ival(t2, "code_rate"), u""),
			(u"GI " + guard) if guard else u"",
		], u" ")
		parts = [
			(u"%s %d" % (C.tr("t2mi_pid"), pid)) if pid >= 0 else u"",
			(u"%s %d" % (C.tr("plp"), plp)) if plp >= 0 else u"",
			radio,
			C.bandwidth_text(t2),
		]
		return {"kind": "t2mi", "title": title, "line": C.join(parts)}
	return None
