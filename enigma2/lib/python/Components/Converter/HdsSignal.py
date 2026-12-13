# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-MARCA: skin HDSatelit, Monea Software pentru HD Satelit, 2026
# Convertorul skinului HDSatelit (hdsatelit.com) pentru valori care se schimba in timp:
# semnal, calitate, BER, tuner, stratul DVB-T2 / DAB.
# Sursa: session.CurrentService. Se pune doar pe pagina tehnica (SecondInfoBar).
#
# Cronometrul merge DOAR cat widgetul se vede (pornit in doSuspend(0), oprit in
# doSuspend(1) si in destroy). Placa se citeste o data la 0,5 s pentru toate
# widgeturile la un loc, nu separat pentru fiecare.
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

# nume -> (metoda, e boolean, interval ms)
TYPES = {
	"Signal": ("_signal", False, 1000),
	"Quality": ("_quality", False, 1000),
	"Ber": ("_ber", False, 1000),
	"Tuner": ("_tuner", False, 1000),
	"Locked": ("_locked", True, 1000),
	"NoLock": ("_no_lock", True, 1000),
	# textul „Fără semnal" doar cand NoLock e adevarat, altfel gol (fereastra video din lista de canale)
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
	# rotirea paginilor: pus o singura data pe ecran (widget fara text); value = pagina activa
	"PageTick": ("_page_tick", False, 500),
	# semnal cinstit: dB doar pe placile cu valoare reala, altfel SNR brut % din driver
	"SnrHonest": ("_snr_honest", False, 1000),
	"SnrLabel": ("_snr_label", False, 1000),
	"SnrIsDb": ("_snr_is_db", True, 1000),
	# 0.7.5 (LCF, baderwabas): SNR-ul in dB pe bara intai. SnrDb: numai valoarea in dB, gol cand placa nu da dB adevarat
	# (tema Pro, langa procente); QualityDb: dB cand placa il da, altfel textul lui Quality, valoarea (bara) ramane a lui
	# Quality (tema Clasic, in locul procentelor, unde randul tehnic nu mai are loc)
	"SnrDb": ("_snr_db", False, 1000),
	"QualityDb": ("_quality_db", False, 1000),
	"TunerState": ("_tuner_state", False, 1000),
	# motor: pozitia din setari si miscarea (doar cand tunerul are motor)
	"RotorPosition": ("_rotor_position", False, 1000),
	"RotorMoving": ("_rotor_moving", True, 1000),
	# receptor: fisiere mici din /proc, citite rar si doar cat widgetul se vede
	"CpuLoad": ("_cpu_load", False, 2000),
	"MemFree": ("_mem_free", False, 5000),
	"Temperature": ("_temperature", False, 2000),
	"Uptime": ("_uptime", False, 30000),
	"StreamClients": ("_stream_clients", False, 5000),
	# 0.8.0 (FX1, tamiciav7): "CPU 23% · RAM 61% · 52 °C" in the channel bar, only with "Procesorul, memoria și
	# temperatura în bara canalului" (config.usage.hds_bara_sistem); read only while the bar is visible
	"SysBar": ("_sys_bar", False, 2000),
	# SysBarOn = randul e pornit din meniu (fundalul lui in tema Pro, ca EcmLineOn); numai alegerea, fara citiri
	"SysBarOn": ("_sys_bar_on", True, 2000),
	"SysCpu": ("_sys_cpu", False, 2000),
	"SysMem": ("_sys_mem", False, 2000),
	"SysTemp": ("_sys_temp", False, 2000),
	# procesorul (cpufreq, numai citire) si reteaua (ruta implicita; Internet printr-o proba pe fir separat)
	"CpuFreq": ("_cpu_freq", False, 2000),
	# pagina 6, coloana procesorului: modul si plafonul, tensiunea, timpul pe fiecare frecventa (Components/HdsProcesor,
	# numai pe imaginea HDSatelit: o citire memorata 2 s, aceeasi pentru ecranul Procesor si web; altundeva gol)
	"CpuMod": ("_cpu_mod", False, 2000),
	"CpuVolt": ("_cpu_volt", False, 2000),
	"CpuTrepte": ("_cpu_trepte", False, 2000),
	"NetIp": ("_net_ip", False, 5000),
	"NetLink": ("_net_link", False, 5000),
	"NetInternet": ("_net_internet", False, 5000),
	# pagina 4: lista CAID-urilor derulabila (CaSys,<n>,<randuri vazute>), sistemul decriptat acum in caseta
	# (CaSysAct / CaSysOn), CaIds, CaCount; EcmRow,<n> = ce spune camul (HdsCommon.ecm_rows), fara cititor si fara
	# adrese.
	# La ceas, fiindca un ECM nou nu trimite niciun eveniment de serviciu.
	"CaSys": ("_ca_sys", False, 2000),
	"CaSysAct": ("_ca_sys_act", False, 2000),
	"CaSysOn": ("_ca_sys_on", True, 2000),
	"CaIds": ("_ca_ids", False, 2000),
	"CaCount": ("_ca_count", False, 2000),
	"EcmRow": ("_ecm_row", False, 2000),
	# bara de jos: sistemul prin care se decripteaza acum, intr-o caseta (AccessBox / AccessBoxOn); celelalte ca text
	# (AccessRest,Box cat e caseta; AccessRest,NoBox = tot accesul cand nu e nimic decriptat acum)
	"AccessBox": ("_access_box", False, 2000),
	"AccessBoxOn": ("_access_box_on", True, 2000),
	"AccessRest": ("_access_rest", False, 2000),
	# bara canalului: randul ECM (HdsCommon.ecm_line: sistemul, CAID-ul, timpul ECM, protocolul), numai cu alegerea
	# „Informația ECM în bara canalului” si cat camul decripteaza canalul; EcmLineOn = randul are text (fundalul lui)
	"EcmLine": ("_ecm_line", False, 2000),
	"EcmLineOn": ("_ecm_line_on", True, 2000),
	# a doua bara, pagina 1: debitul masurat pe DVB (HdsCommon.debit_text; „Debitul în a doua bară”): Debit = videoul si
	# sunetul, Debit,Label[,Upper] = eticheta numai langa o valoare, Debit,Stat = minimul, maximul si media videoului.
	# La ceas de 1 s: numaratorul din demux se opreste singur dupa 5 s fara intrebari
	"Debit": ("_debit", False, 1000),
	# pagina 5: randul scurt din banda dupa o inregistrare pusa din bara
	"EpgNote": ("_epg_note", False, 1000),
}

# tipurile care pot arata eticheta cititorului (HdsCommon.ecm_sursa)
ECM_CITITOR = ("_ecm_row", "_ecm_line", "_ecm_line_on")

GOOD = 55
WARN = 30
EMPTY = ("", False, 0)

# CpuLoad: procentul e diferenta a doua citiri din /proc/stat. Prima citire se face cand se construieste ecranul. La
# prima afisare, fara o diferenta proaspata, HdsCommon.cpu_load da masurarea pazei procesorului (imaginea HDSatelit);
# fara ea, cat caseta n-a aratat inca un procent, citirea noua se face dupa numai CPU_PAS_SCURT_S de la cea dinainte,
# iar sondajul urmator vine dupa CPU_SONDAJ_SCURT_MS (de cel mult CPU_SONDAJE_SCURTE ori), nu dupa 2 s.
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
				# P<n>: gol si fara citiri cat pagina n nu se vede; OnS/OnC/OnT/OnDvb/OnIp: doar la felul acela de receptie
				self._page, self._filters = C.parse_page_filters(self._opts)
				if self._page:
					C.page_subscribe(self, self._page)
				if name == "CaSys" and len(self._opts) > 1:
					C.ca_visible(self._opts[1])
				# eticheta cititorului (Arată hop-urile și cititorul): redesenat pe loc inainte de o captura
				if self._fn in ECM_CITITOR and hasattr(C, "ecm_inregistreaza"):
					C.ecm_inregistreaza(self)
				if name == "CpuLoad":
					# prima citire cat se face ecranul: la aratare e deja una cu care se face diferenta
					C.cpu_sample()
			# doar intervalul; timerul porneste cand widgetul se vede
			self.poll_interval = self._interval
		except Exception as e:
			self._fn = None
			if C is not None:
				C.log_once("HdsSignal init", e)

	# ------------------------------------------------------------ legatura cu enigma2

	def _hidden_page(self):
		"""Pagina lui nu se vede: alta pagina activa sau ecranul cu pagini ascuns (HdsCommon.page_hidden)."""
		if not self._page or C is None:
			return False
		ascunsa = getattr(C, "page_hidden", None)
		if ascunsa is not None:
			return ascunsa(self._page)
		return C.page_active() != self._page

	def doSuspend(self, suspended):
		try:
			if suspended:
				self.poll_enabled = False
				if self._fn == "_page_tick" and C is not None:
					C.page_stop()
				if self._fn in ECM_CITITOR:
					# ecranul ascuns nu tine eticheta cititorului in widget (un ecran ascuns se poate citi sau captura)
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
				if what[1] not in _EVENTS:
					return
				if C is not None and _eveniment_citire[0] is not what:
					from Components.Converter.HdsInfo import invalideazaCitiriPagina
					invalideazaCitiriPagina(what)
					_layer_memo.update(t=-1000.0, ref=None, val=None)
					_eveniment_citire[0] = what
				if what[1] == _EV_START:
					self._lipsa_ref = None
					self._lipsa_din = None
				if what[1] == _EV_START and C is not None:
					C.refresh_lang()
				self._fok = None
				self._ctx = None
			self._what = what if kind == self.CHANGED_SPECIFIC else None
			self._val = None
			if self._hidden_page():
				return  # pagina lui nu se vede: iese inainte de orice citire din placa
			Converter.changed(self, what)
		except Exception as e:
			if C is not None:
				C.log_once("HdsSignal changed", e)

	def _page_events(self, kind, what):
		"""PageTick: la tic muta pagina cand ii vine randul; la zap reporneste de la pagina 1; la EPG nou reface lista."""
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
					# lista ghidului se reciteste inainte de a se hotari paginile valide (convertoarele HdsInfo pot primi
					# acelasi eveniment dupa PageTick)
					C.epg_changed(what)
				C.page_tick(C.Reader(self.source, what), True)

	def _on_page(self):
		"""Chemat de HdsCommon.page_set cand pagina acestui convertor intra sau iese de pe ecran."""
		try:
			vechi = self._val
			self._val = None
			self._what = None
			self._fok = None
			self._ctx = None
			if self._fn == "_cpu_load":
				# pagina intra: procentul se cere iar cu pasul scurt; pagina iese: sondajul inapoi la intervalul lui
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
		"""Date comune ca HdsInfo dupa alegerea unei piste sau reimprospatare."""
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
			# Cititorul poate tine serviciul nativ numai cat se calculeaza acest camp.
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

	# ------------------------------------------------------------ citiri

	def _service_ref(self):
		r = self._reader()
		return r.service(), r.sref()

	def _status(self, chei=None):
		# chei: numai ce arata convertorul (pe Vu+ fiecare valoare e o citire pe I2C, vezi HdsCommon.frontend_status)
		service, sref = self._service_ref()
		if service is None:
			return None, sref
		return C.frontend_status(service, sref, chei), sref

	def _pct(self, key):
		# la un post DAB+ / program DVB-T2 prin releu frontend_status da tunerul care tine purtatorul (receptie.json),
		# iar fara date None: bara ramane goala, nu „0%”
		st, sref = self._status((key,))
		if st:
			return C.percent16(st.get(key))
		return None

	def _iptv(self):
		"""Starea fluxului, cand canalul redat e de internet (Components/HdsIptvAdrese.py), altfel None."""
		r = self._reader()
		sref = r.sref() if r.info() is not None else u""
		if not sref or "8897/tv/" not in sref:
			return None
		try:
			from Components import HdsIptvAdrese
			return HdsIptvAdrese.stareCale(sref)
		except Exception as e:
			C.log_once("HdsSignal iptv", e)
			return None

	def _signal(self):
		f = self._iptv()
		if f is not None:
			# timpul de raspuns al serverului, in locul semnalului: bara plina pana la 100 ms, goala la o secunda
			ms = f.get("raspuns_ms")
			if ms is None:
				return (u"", 0)
			return (u"%d ms" % ms, max(5, min(100, 110 - ms // 10)))
		p = self._pct("power")
		return (u"%d%%" % p, p) if p is not None else (u"", 0)

	def _quality(self):
		f = self._iptv()
		if f is not None:
			# viteza, in locul calitatii; bara arata cat e in tampon (plina de la 5 secunde)
			from Components.HdsIptvRedare import textViteza
			s = f.get("tampon_s")
			return (textViteza(f.get("viteza")), min(100, int((s or 0) * 20)))
		p = self._pct("quality")
		return (u"%d%%" % p, p) if p is not None else (u"", 0)

	def _ber(self):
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
		# Tunerul are timp sa se acorde dupa schimbarea canalului.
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

	# ------------------------------------------------------------ stratul DVB-T2 / DAB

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

	# ------------------------------------------------------------ semnal cinstit

	def _kind(self):
		"""(fel receptie din transponder, tunerul, pozitia orbitala), tinut pana la urmatorul eveniment de serviciu."""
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
		snr, db = self._snr()
		if db is not None:
			return (C.fmt_dec(db, 1) + u" dB", min(100, int(db)))
		raw = C.snr_raw_pct(snr) if snr else None
		if raw is None:
			return (u"", 0)
		return (u"%d%%" % raw, raw)

	def _snr_label(self):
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
		"""SNR in dB (de pilda 12,4 dB) numai cand placa da o valoare adevarata (C.snr_db_honest); altfel gol, nu procente:
		procentele sunt deja in CALITATE, langa. Gol si cand omul a ales procentele (0.7.7, SRF: C.semnal_in_db)."""
		if not C.semnal_in_db():
			return (u"", 0)
		db = self._snr()[1]
		if db is None:
			return (u"", 0)
		return (C.fmt_dec(db, 1) + u" dB", min(100, int(db)))

	def _quality_db(self):
		"""Valoarea de langa CALITATE: SNR in dB cand placa da o valoare adevarata, altfel procentele (si viteza la
		canalele de internet), ca Quality; valoarea numerica ramane a lui Quality. Cu procentele alese (0.7.7, SRF:
		C.semnal_in_db) ramane Quality, ca inainte de LCF."""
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
		"""Unde e antena: satelitul si, cu USALS pe imaginea HDSatelit, unghiul motorului. Cand setarile nu au ultima
		pozitie, dar tunerul are semnal pe satelitul cerut, antena e acolo."""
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
		# proaspata din HdsProcesor (citirea de 2 s) unde exista; altfel senzorul citit de HdsCommon (memorat 20 s)
		t = C.procesor_temperatura()
		if t is None:
			t = C.temperature()
		return (u"%d °C" % t, min(100, t)) if t is not None else (u"", 0)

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
		iface, ip, wifi = C.net_default()
		return ip if iface else C.tr("net_none")

	def _net_link(self):
		return C.net_link_text()

	def _net_internet(self):
		return C.net_internet_text()

	# ------------------------------------------------------------ pagina 4 si bara de jos: accesul, camul

	def _reader(self):
		"""Un cititor pe calcul; valorile Python sunt comune numai aceleiasi ture GUI."""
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

	def _access_box_on(self):
		return bool(C.active_system_short(self._reader()))

	def _access_rest(self):
		r = self._reader()
		act = C.ecm_active(r)
		if "Box" in self._opts:
			# langa caseta locul e mic: Max<n> = cel mult n litere (skinul le masoara pe fontul lui); sistemele care nu
			# incap se sar, lista intreaga e pe pagina accesului
			n = 0
			for o in self._opts:
				if o.startswith("Max") and o[3:].isdigit():
					n = int(o[3:])
			return C.access_short(r, act, n) if act > 0 else u""
		if "NoBox" in self._opts:
			return u"" if act > 0 else C.access_short(r)
		return C.access_short(r, act)

	def _semnal_bara(self):
		"""0.8.0 DBB0 (dorinelu, forum 795, Vu+ Solo4K): "dB si BER in bara canalului" (config.usage.hds_db_ber_bara, Nu din
		fabrica): SNR-ul in dB (cand placa il da) si BER-ul, ca pe pagina Receptie si semnal, la coada randului ECM din
		bara canalului; gol cu Nu, pe canalele fara tuner sau fara citire. Aceeasi citire a tunerului ca pagina."""
		if not C.optiune_usage("hds_db_ber_bara", False):
			return u""
		# numai cu tunerul prins pe semnal: la o inregistrare redata sau fara semnal BER-ul ar fi un 0 fals
		st, sref = self._status(("ber", "lock"))
		if not st or C.ival(st, "lock") != 1:
			return u""
		ber = C.ival(st, "ber")
		if ber < 0:
			return u""
		db = self._snr_db()[0]
		return C.join([db, u"BER %d" % ber])

	def _ecm_line(self):
		"""Semnalul ramane la coada; forma compacta se masoara cu fontul final."""
		semnal = self._semnal_bara()
		from Components.HdsEcmTema import compact, randBara
		cititor = False if semnal else not self._fara_cititor
		text = C.ecm_line(self._reader(), cititor, campuri=True) if compact() else C.ecm_line(self._reader(), cititor)
		return randBara(self, text, semnal)

	def _ecm_line_on(self):
		return bool(self._ecm_line())

	def _ecm_reimprospateaza(self):
		"""Chemat de HdsCommon cand eticheta cititorului se ascunde (o captura urmeaza): textul nou acum, si pe un ecran
		ascuns."""
		self._val = None
		Converter.changed(self, (self.CHANGED_POLL,))

	def _debit(self):
		fel = u"Label" if "Label" in self._opts else (u"Stat" if "Stat" in self._opts else u"")
		_service, sref = self._service_ref()
		t = C.debit_text(self._reader(), sref, fel)
		return C.upper(t) if (t and "Upper" in self._opts) else t

	# ------------------------------------------------------------ pagina 5: randul scurt din banda

	def _epg_note(self):
		t = C.epg_note()
		if t:
			self._note_on = True
		elif getattr(self, "_note_on", False):
			# randul a expirat: textele tastelor colorate (HdsInfo EpgKey) se scriu din nou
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
	"""{'kind': 't2mi'|'dab', 'title': u'', 'line': u''} sau None."""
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
