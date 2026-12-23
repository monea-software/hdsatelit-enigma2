# Modified by moneasoftware.com and hdsatelit.com, 2026
import sys
import time
from enigma import eComponentScan, iDVBFrontend
from Components.NimManager import nimmanager as nimmgr


def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: error reasons are translated at display."""
	return text


# HDSatelit: remaining time and summary at the end of the scan.
# DVB service types (EN 300 468, service_type) for summary: TV, on DECLARED codec (MPEG-2, H.264, HEVC, of which 4K
# only HEVC declared UHD 0x20; 0x01 = no codec declared), and radio. Nothing called HD without proof: declared type
# does not state resolution (SCN1312A). Types: Components/HdsCautareTv.felul.
SERVICE_TYPES_TV = (0x01, 0x11, 0x16, 0x19, 0x1c, 0x1f, 0x20, 0x86, 0xc3)
SERVICE_TYPES_RADIO = (0x02, 0x0a)
TYPE_KEYS = ("tv", "mpeg2", "h264", "hevc", "uhd", "nedeclarat", "radio", "other")


def hdsFelul(service_type, name=""):
	"""Components/HdsCautareTv.felul, with fallback by type when the module is missing (old PC samples)."""
	try:
		from Components.HdsCautareTv import felul
	except ImportError:
		try:
			from HdsCautareTv import felul
		except ImportError:
			felul = None
	if felul is not None:
		return felul(service_type, name)
	if service_type in SERVICE_TYPES_RADIO:
		return "radio"
	if service_type not in SERVICE_TYPES_TV:
		return "date"
	return {0x11: "mpeg2", 0x16: "h264", 0x19: "h264", 0x1c: "h264", 0x1f: "hevc", 0x20: "uhd"}.get(service_type, "tv")


def confirmScanResults():
	try:
		from Components.config import config
		return bool(config.usage.hds_scan_confirm.value)
	except (AttributeError, KeyError):
		return False


def showScanSignal():
	try:
		from Components.config import config
		return bool(config.usage.hds_scan_signal.value)
	except (AttributeError, KeyError):
		return False


def markMissingServices():
	"""Common TV/web option; absence of configuration keeps existing behavior."""
	try:
		from Components.config import config
		return bool(config.usage.hds_scan_missing.value)
	except (AttributeError, KeyError):
		return False

SCAN_ONLY_FREE = eComponentScan.scanOnlyFree
SCAN_REMOVE_SERVICES = getattr(eComponentScan, "scanRemoveServices", 4)

ETA_SAMPLES = 10     # Media on the last N finished transponders.
ETA_STEP = 10        # Seconds; estimate is rounded to 10 s.
ETA_MIN = 10         # While scanning is running, it never shows less than 10 s.


def hdsTimpCautare():
	"""Components/HdsTimpCautare.py (times learned from previous scans), or None if missing."""
	try:
		from Components import HdsTimpCautare
	except ImportError:
		try:
			import HdsTimpCautare  # on PC, in tests, Components is actually the module folder.
		except ImportError:
			return None
	return HdsTimpCautare

def durationText(seconds):
	"""3 min 20 s / 45 s / 1 h 5 min; units are the same in all image languages."""
	seconds = max(0, int(round(seconds)))
	hours, rest = divmod(seconds, 3600)
	minutes, secs = divmod(rest, 60)
	if hours:
		return "%d h %d min" % (hours, minutes) if minutes else "%d h" % hours
	if minutes:
		return "%d min %d s" % (minutes, secs) if secs else "%d min" % minutes
	return "%d s" % secs

def satelliteName(orb_pos):
	try:
		sat_name = str(nimmgr.getSatDescription(orb_pos))
	except KeyError:
		sat_name = ""
	# Name with position in front, written as in the rest of the image (Components/HdsGrade.numeSatelit): '19.2E Astra 1N/1P" from
	# satellites.xml becomes '19,2°E Astra 1N/1P"; position from name, when the name has it; without name, the position.
	try:
		from Components.HdsGrade import numeSatelit
	except ImportError:  # on PC, in tests, Components is actually the module folder.
		from HdsGrade import numeSatelit
	return numeSatelit(orb_pos, sat_name)

class ServiceScan:

	Idle = 1
	Running = 2
	Done = 3
	Error = 4

	# HDSatelit: reasons were displayed in English, without _(); now they are translated at display (errorText).
	Errors = {
		0: N_("error starting scanning"),
		1: N_("error while scanning"),
		2: N_("no resource manager"),
		3: N_("no channel list")
		}

	def errorText(self, code):
		return _(self.Errors.get(code, "error while scanning"))

	hdsReluare = False

	def hdsIntrerupe(self):
		if self.state != self.Running:
			return
		if not self.hdsReluare:
			self.hdsReluare = True
			if hasattr(self.scan, "hdsPauza"):
				self.scan.hdsPauza(True)
		self.hdsArataPauza()

	def hdsArataPauza(self):
		self.text.setText(_("Scanare întreruptă. Listă incompletă."))
		self.network.setText(_("Reiei de unde ai rămas?"))
		self.transponder.setText(_("OK reia, EXIT oprește"))
		if self.etaLabel is not None:
			self.setLabel(self.etaLabel, "")

	def hdsReia(self):
		if not self.hdsReluare:
			return
		self.hdsReluare = False
		self.lastCompletion = None  # Response wait not included in learned time on TP
		self.etaShown = None
		if hasattr(self.scan, "hdsPauza"):
			self.scan.hdsPauza(False)
		# If current TP still being read, resumption emits no event.
		if self.state == self.Running and not self.hdsReluare:
			self.scanStatusChanged()

	def scanStatusChanged(self):
		if self.state == self.Running:
			self.progressbar.setValue(self.scan.getProgress())
			self.lcd_summary.updateProgress(self.scan.getProgress())
			self.hdsAfisaj(self.scan.getProgress())
			if self.scan.isDone():
				errcode = self.scan.getError()

				if (errcode and not getattr(self, "hdsInFundal", False)
						and getattr(self, "hdsCuReluare", False) and getattr(self.scan, "hdsFaraTuner", lambda: False)()):
					# Last completed TP did not emit evtUpdate on transition to next.
					self.noteProgress(None)
					self.hdsIntrerupe()
					return
				self.hdsReluare = False
				if errcode == 0:
					self.state = self.Done
				else:
					self.state = self.Error
					self.errorcode = errcode
				self.network.setText("")
				self.transponder.setText("")
			else:
				self.text.setText(_("scan in progress - %d%% done!") % self.scan.getProgress() + ' ' + _("%d services found!") % (self.foundServices + self.scan.getNumServices()))
				transponder = self.scan.getCurrentTransponder()
				network = ""
				tp_text = ""
				if transponder:
					tp_type = transponder.getSystem()
					if tp_type == iDVBFrontend.feSatellite:
						tp = transponder.getDVBS()
						network = satelliteName(tp.orbital_position)
						tp_text = ("%s %s %d%c / %d / %s") %( { tp.System_DVB_S : "DVB-S",
							tp.System_DVB_S2 : "DVB-S2" }.get(tp.system, tp.System_DVB_S),
							{ tp.Modulation_Auto : "Auto", tp.Modulation_QPSK : "QPSK",
								tp.Modulation_8PSK : "8PSK", tp.Modulation_QAM16 : "QAM16",
								tp.Modulation_16APSK : "16APSK", tp.Modulation_32APSK : "32APSK" }.get(tp.modulation, tp.Modulation_QPSK),
							tp.frequency//1000,
							{ tp.Polarisation_Horizontal : 'H', tp.Polarisation_Vertical : 'V', tp.Polarisation_CircularLeft : 'L',
								tp.Polarisation_CircularRight : 'R' }.get(tp.polarisation, tp.Polarisation_Horizontal),
							tp.symbol_rate//1000,
							{ tp.FEC_Auto : "AUTO", tp.FEC_1_2 : "1/2", tp.FEC_2_3 : "2/3",
								tp.FEC_3_4 : "3/4", tp.FEC_5_6 : "5/6", tp.FEC_7_8 : "7/8",
								tp.FEC_8_9 : "8/9", tp.FEC_3_5 : "3/5", tp.FEC_4_5 : "4/5",
								tp.FEC_9_10 : "9/10", tp.FEC_None : "NONE" }.get(tp.fec, tp.FEC_Auto))
					elif tp_type == iDVBFrontend.feCable:
						network = _("Cable")
						tp = transponder.getDVBC()
						tp_text = ("DVB-C %s %d / %d / %s") %( { tp.Modulation_Auto : "AUTO",
							tp.Modulation_QAM16 : "QAM16", tp.Modulation_QAM32 : "QAM32",
							tp.Modulation_QAM64 : "QAM64", tp.Modulation_QAM128 : "QAM128",
							tp.Modulation_QAM256 : "QAM256" }.get(tp.modulation, tp.Modulation_Auto),
							tp.frequency,
							tp.symbol_rate//1000,
							{ tp.FEC_Auto : "AUTO", tp.FEC_1_2 : "1/2", tp.FEC_2_3 : "2/3",
								tp.FEC_3_4 : "3/4", tp.FEC_5_6 : "5/6", tp.FEC_7_8 : "7/8",
								tp.FEC_8_9 : "8/9", tp.FEC_None : "NONE" }.get(tp.fec_inner, tp.FEC_Auto))
					elif tp_type == iDVBFrontend.feTerrestrial:
						network = _("Terrestrial")
						tp = transponder.getDVBT()
						tp_text = ("DVB-T %s %d %s") %( { tp.Modulation_QPSK : "QPSK",
							tp.Modulation_QAM16 : "QAM16", tp.Modulation_QAM64 : "QAM64",
							tp.Modulation_Auto : "AUTO" }.get(tp.modulation, tp.Modulation_Auto),
							tp.frequency,
							{ tp.Bandwidth_8MHz : "Bw 8MHz", tp.Bandwidth_7MHz : "Bw 7MHz", tp.Bandwidth_6MHz : "Bw 6MHz",
								tp.Bandwidth_Auto : "Bw Auto" }.get(tp.bandwidth, tp.Bandwidth_Auto))
					elif tp_type == getattr(iDVBFrontend, "feATSC", 3):
						# ATS0312A: „ATSC 8VSB 503 MHz (RF 19)”
						tp = transponder.getATSC()
						network = "ATSC"
						from Tools.Transponder import canalAtsc
						canal = canalAtsc(tp.frequency)
						tp_text = "%s %s %d MHz%s" % ("ATSC" if tp.system == 0 else _("Cablu SUA"),
							{0: "AUTO", 1: "QAM16", 2: "QAM32", 3: "QAM64", 4: "QAM128", 5: "QAM256", 6: "8VSB",
								7: "16VSB"}.get(tp.modulation, "AUTO"),
							tp.frequency // 1000000, (" (RF %d)" % canal) if canal else "")
					else:
						print("unknown transponder type in scanStatusChanged")
				self.network.setText(network)
				self.transponder.setText(tp_text)
				self.noteProgress(transponder)
				self.hdsNumarInAsteptare = True
				self.hdsReimprospateaza()
				if self.hdsReluare:
					self.hdsArataPauza()

		if self.state == self.Done or self.state == self.Error:
			# HDSatelit: pass counters are added only once, at the end of it.
			if not self.passFinished:
				self.finishPass()
			if self.run != len(self.scanList) - 1:
				if self.state == self.Done:
					self.text.setText(_("scan done!") + ' ' + _("%d services found!") % self.foundServices)
				else:
					self.text.setText(_("ERROR - failed to scan (%s)!") % self.errorText(self.errorcode))
				self.execEnd()
				self.run += 1
				self.execBegin()
			else:
				self.hdsOcupat(False)
				self.showResult()
				if getattr(self, "hdsInFundal", False):
					self.hdsGataInFundal()

	def __init__(self, progressbar, text, servicelist, passNumber, scanList, network, transponder, frontendInfo, lcd_summary, eta=None, transponders=None, result=None, networkCard=None):
		self.foundServices = 0
		self.progressbar = progressbar
		self.text = text
		self.servicelist = servicelist
		self.passNumber = passNumber
		self.scanList = scanList
		self.hdsTotalInitial = None
		self.hdsSchimbareLista = ""
		self.frontendInfo = frontendInfo
		self.transponder = transponder
		self.network = network
		self.run = 0
		self.lcd_summary = lcd_summary
		# HDSatelit: optional labels (HDSatelit screen has them, other screens do not provide
		# them): remaining time, "Transponders: 12 of 89" and summary at the end.
		self.etaLabel = eta
		self.transpondersLabel = transponders
		self.resultLabel = result
		self.startTime = None
		self.durations = []          # Seconds per transponder, last ETA_SAMPLES.
		self.etaShown = None         # last displayed estimate (seconds, rounded)
		self.tpDoneBase = 0          # transponders finished in previous passes
		self.tpTotalBase = 0         # And how many were to be scanned in them (on error there can be more).
		self.tpUnavailableBase = 0
		self.unavailableKnown = True
		self.newServices = 0         # None = unknown (binary without getNewServices).
		self.typeCounts = dict.fromkeys(TYPE_KEYS, 0)
		self.typesKnown = True
		self.passErrors = []
		self.passFinished = False
		# Learned time (Components/HdsTimpCautare.py): what was measured in the current pass, per position, is learned
		# at its end; plan of each pass (type, positions, how many transponders) and if its tuner has a motor.
		self.passMeasured = []       # (position, seconds) per transponder.
		self.plans = {}
		self.motorRuns = {}
		self.posSeen = set()
		self.rotorStart = None
		self.motorCache = None
		# Scan result for /api/scan-latest (Components/HdsScanareUltima.py); None until the first pass or
		# on a core without getFoundServices.
		self.hdsUltima = None
		self.hdsFaraTv = []
		# Networks read from NIT at the end of the scan (Components/HdsRetele.rezumat) and their box on the
		# screen: {"title", "name", "data", "hint"} (HDSatelit screen labels); without box, rows in summary.
		self.hdsRetele = []
		self.networkCard = networkCard or {}
		# Who held the tuner when the pass could not start (hdsCineTineTunerul), for the row at the end; None = unknown,
		# general phrase remains.
		self.hdsMotivTuner = None
		self.confirmResults = confirmScanResults()
		self.confirmResolved = False
		self.resultsKept = False
		self.pendingResults = []
		self.pendingNetwork = None
		self.firstResult = None
		self.hdsOperatorStare = None
		self.hdsOperatorMesaj = ""
		# SCN1312A: list from the screen without data services, with type and duplicates tightened (HdsCautareTv.ListaGasite),
		# and type count of the right panel and web page (free/encrypted/new from getFoundServices, per transponder).
		try:
			from Components.HdsCautareTv import ListaGasite
			self.hdsLista = ListaGasite(getattr(servicelist, "len", 10))
		except Exception as e:
			print("[ServiceScan] lista canalelor gasite: %r" % (e,))
			self.hdsLista = None
		self.hdsNumarBaza = None
		self.hdsNumarTrecere = None
		self.hdsCitireLa = 0.0
		self.hdsNumarInAsteptare = False

	HDS_CITIRE_S = 3.0   # At most one read of found services (getFoundServices) every so many seconds.

	def hdsPuneRanduri(self):
		texte = self.hdsLista.texte()
		try:
			self.servicelist.list = texte
			self.servicelist.l.setList(texte)
		except AttributeError:
			pass

	def hdsReimprospateaza(self, acum=False, servicii=None):
		"""Free / encrypted / new and "encrypted" mark in the list: from services found so far in the current pass."""
		if self.hdsLista is None or not hasattr(getattr(self, "scan", None), "getFoundServices"):
			return
		t = time.monotonic()
		if not acum and t - self.hdsCitireLa < self.HDS_CITIRE_S:
			return
		self.hdsCitireLa = t
		self.hdsNumarInAsteptare = False
		try:
			if servicii is None:
				if not self.scan.getNumServices():
					return          # Nothing found yet: no read.
				servicii = self.scan.getFoundServices()
			from Components.HdsCautareTv import numara_trecerea
			inst = getattr(self, "hdsInstantaneu", None)
			vechi = getattr(inst, "date", None) if inst else None
			if getattr(self, "hdsCacheTrecere", None) is None or self.hdsCacheTrecere[0] != (self.run, vechi is not None):
				self.hdsCacheTrecere = ((self.run, vechi is not None), {})
			# Keep the nine-field result API intact for existing clients.
			marcate = self.scan.getScrambledServiceKeys() if hasattr(self.scan, "getScrambledServiceKeys") else ()
			n, codate = numara_trecerea(servicii, vechi, self.hdsCacheTrecere[1], marcate)
		except Exception as e:
			print("[ServiceScan] numaratoarea pe tipuri: %r" % (e,))
			return
		self.hdsNumarTrecere = n
		if self.hdsLista.marcheaza_codate(codate):
			self.hdsPuneRanduri()

	# ---- SCN1312A: background scan (config.usage.hds_scan_fundal; Screens/ServiceScan.hdsTreceInFundal) ----

	def hdsMutaInFundal(self):
		"""Screen closes, scan continues: screen labels (cleared on closing) are replaced with ones showing
		nothing, and the object remains held in Components/HdsCautareTv.FUNDAL until the end."""
		from Components.HdsCautareTv import Gol, FUNDAL
		gol = Gol()
		self.progressbar = self.text = self.servicelist = self.passNumber = gol
		self.network = self.transponder = self.frontendInfo = self.lcd_summary = gol
		self.etaLabel = self.transpondersLabel = self.resultLabel = None
		self.networkCard = {}
		self.hdsInFundal = True
		if self not in FUNDAL:
			FUNDAL.append(self)

	def hdsGataInFundal(self):
		"""End of a scan left in the background: short message with summary, then the object is released."""
		from Components.HdsCautareTv import FUNDAL
		try:
			randuri = self.resultLines()[:4]
		except Exception as e:
			print("[ServiceScan] rezumatul cautarii din fundal: %r" % (e,))
			randuri = [_("Canale găsite: %d") % self.foundServices]
		print("[ServiceScan] cautarea din fundal s-a terminat: %d canale, mesajul pe ecran" % self.foundServices)
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text="\n".join([_("Căutarea de canale din fundal s-a terminat.")] + randuri),
				type=MessageBox.TYPE_INFO, timeout=15, id="HdsCautareFundal")
		except Exception as e:
			print("[ServiceScan] mesajul de la sfarsitul cautarii din fundal: %r" % (e,))
		try:
			self.execEnd()
		except Exception as e:
			print("[ServiceScan] eliberarea cautarii din fundal: %r" % (e,))
		self.hdsInFundal = False
		if self in FUNDAL:
			FUNDAL.remove(self)

	def hdsNumarare(self):
		"""All panel counts must describe the same services, including between reads."""
		if not getattr(self, "typesKnown", False):
			return None
		# A long tune may have no progress events after the last group of services.
		if not self.passFinished and getattr(self, "scan", None) is not None and self.hdsNumarInAsteptare:
			self.hdsReimprospateaza()
		from Components.HdsCautareTv import aduna
		if self.hdsNumarTrecere is not None:
			return aduna(self.hdsNumarBaza, self.hdsNumarTrecere)
		if self.hdsNumarBaza is not None and self.passFinished:
			# Match the final summary, which uses the native count after insertion.
			return dict(self.hdsNumarBaza, nou=self.newServices)
		return self.hdsNumarBaza

	def doRun(self):
		self.scan = eComponentScan()
		self.hdsOperatorCriteriu = self.scanList[self.run].get("hds_operator")
		self.hdsOperatorStare = None
		if self.hdsOperatorCriteriu is not None and hasattr(self.scan, "deferResults"):
			self.scan.deferResults(True)
		if self.confirmResults:
			if hasattr(self.scan, "deferResults"):
				self.scan.deferResults(True)
			else:
				self.confirmResults = False
		self.frontendInfo.frontend_source = lambda : self.scan.getFrontend()
		self.feid = self.scanList[self.run]["feid"]
		self.flags = self.scanList[self.run]["flags"]
		# Native value passes through eComponentScan.start without modification.
		if markMissingServices() and not (self.flags & (4 | 256)):
			self.flags |= 512  # eDVBScan.hdsMarcareLipsuri
		self.state = self.Idle
		# HDSatelit: exact counters come from the core (eComponentScan.getTranspondersDone etc.); on
		# an older binary, without them, counting is done here, from the current transponder.
		self.hasCounters = hasattr(self.scan, "getTranspondersDone") and hasattr(self.scan, "getTranspondersTotal")
		if not hasattr(self.scan, "getTranspondersUnavailable"):
			self.unavailableKnown = False
		if not hasattr(self.scan, "getLastServiceType"):
			self.typesKnown = False
		self.passFinished = False
		self.hdsCitireLa = time.monotonic()
		self.hdsCacheTrecere = self.hdsNumarTrecere = self._hdsTinta = None
		self._hdsSemnalLa = self._scanSignalAt = -100
		self.passTypeCounts = dict.fromkeys(TYPE_KEYS, 0)
		self.passStart = time.monotonic()
		if self.startTime is None:
			self.startTime = self.passStart
		self.lastCompletion = None   # First pass through transponder is not measured (motor can rotate for a minute).
		self.lastCompletedPos = None
		self.currentPos = None
		self.passDone = 0
		self.passTotal = len(self.scanList[self.run]["transponders"])
		self.fallbackSeen = 0
		self.fallbackKey = None
		self.passMeasured = []
		self.posSeen = set()
		# Antenna position at pass start (read once) and remaining rotations, recalculated only when the pass, current
		# position, or reached positions change (remaining time is requested a few times per second).
		self.rotorStart = self.knownRotorPosition() if self.hasMotor(self.run) else None
		self.motorCache = None
		self.scanStatusChanged()

		for x in self.scanList[self.run]["transponders"]:
			self.scan.addInitial(x)

	def updatePass(self):
		size = len(self.scanList)
		if size > 1:
			self.passNumber.setText(_("pass") + " " + str(self.run + 1) + "/" + str(size) + " (" + _("Tuner") + " " + str(self.scanList[self.run]["feid"]) + ")")

	def hdsAfisaj(self, procent):
		# HDSatelit: scan percentage on the front display ("Channel scan" message from Components/HdsAfisaj.py, only
		# if chosen): holds 15 s after each change (scan sometimes stays long on a transponder), 3 s at the
		# end. An error here does not reach the scan.
		try:
			from Components import HdsAfisaj
			HdsAfisaj.mesaj("evenimente.cautare", max(0, min(100, int(procent))), 15.0 if procent < 100 else 3.0)
		except Exception:
			pass

	def hdsOcupat(self, da):
		# HDSatelit: while scan is running, the receiver watchdog does not restart the
		# interface ("busy" sign from Components/HdsPaznic.py, written on the spot, before tuning and motor movement; otherwise
		# the watchdog could stop enigma2 in the middle of a motor scan). An error here does not reach the scan.
		try:
			from Components import HdsPaznic
		except ImportError:
			return
		cheie = "scanare-%d" % id(self)
		if da:
			HdsPaznic.ocupat(cheie, HdsPaznic.MOTIV_SCANARE, HdsPaznic.DURATA_SCANARE_S)
		else:
			HdsPaznic.liber(cheie)

	def execBegin(self):
		# Another window temporarily covered screen. Core and signals still active.
		if hasattr(self, "scan"):
			return
		self.hdsOcupat(True)
		if self.run == 0 and any(x["flags"] & SCAN_REMOVE_SERVICES for x in self.scanList):
			self.hdsTotalInitial = self.hdsTotalServicii()
			self.hdsSchimbareLista = ""
		if getattr(self, "hdsInstantaneu", None) is None:
			# SCN1312A: previous list, for "missing" in summary (read on a thread).
			try:
				from Components.HdsCautareTv import Instantaneu
				self.hdsInstantaneu = Instantaneu()
			except Exception as e:
				print("[ServiceScan] lista de dinainte: %r" % (e,))
				self.hdsInstantaneu = False
		self.doRun()
		self.hdsUltimaIncepe()
		self.updatePass()
		self.scan.statusChanged.get().append(self.scanStatusChanged)
		self.scan.newService.get().append(self.newService)
		self.servicelist.clear()
		self.state = self.Running
		self.hdsElibereazaTunerul()
		if self.hdsOperatorCriteriu is not None:
			from Components.HdsOperatoriSatelit import cerere_nativa
			err = -1
			if hasattr(self.scan, "deferResults"):
				with cerere_nativa(self.hdsOperatorCriteriu) as stare:
					self.hdsOperatorStare = stare
					err = self.scan.start(self.feid, self.flags)
					if not stare.get("preluata"):
						err = -1
			if err:
				self.hdsOperatorMesaj = _("Căutare incompletă: selecția operatorului nu a putut porni. Lista existentă a fost păstrată.")
		else:
			err = self.scan.start(self.feid, self.flags)
			elibereaza = getattr(self, "hdsElibereaza", None)
			if err and elibereaza is not None and elibereaza():
				# SCN1312A: channel left running held the tuner; eComponentScan does not start twice, so the pass is
				# done again, with a new object, after stopping the channel.
				self.scan.statusChanged.get().remove(self.scanStatusChanged)
				self.scan.newService.get().remove(self.newService)
				self.doRun()
				self.scan.statusChanged.get().append(self.scanStatusChanged)
				self.scan.newService.get().append(self.newService)
				self.state = self.Running
				self.hdsElibereazaTunerul()
				err = self.scan.start(self.feid, self.flags)
		self.frontendInfo.updateFrontendData()
		self.hdsMotivTuner = None
		if err:
			self.state = self.Error
			self.errorcode = 0
			self.hdsMotivTuner = self.hdsCineTineTunerul()
		self.refreshEta()
		self.scanStatusChanged()

	# ---- HDSatelit: satellite tuner assigned to scan ----

	@staticmethod
	def hdsTunerSatelit(feid):
		"""Scan tuner is satellite (or unknown): only then can DAB+ / DVB-T2 streams via satellite hold it.
		A cable or terrestrial scan does not stop anything from satellite."""
		try:
			return bool(nimmgr.nim_slots[feid].isCompatible("DVB-S"))
		except Exception:
			return True

	def hdsElibereazaTunerul(self):
		"""Just before eComponentScan.start, which takes the tuner with allocateRawChannel(feid) (lib/components/scan.cpp)
		and crashes if someone else holds it ("could not start"). The screen stopped the service with nav.stopService(),
		which does not go through zap extensions: a DVB-T2 program or a DAB+ station via satellite (relay and its 8001
		session) would still hold the tuner for ~20 s (controller guard, then session holding), and the scan would crash
		on the spot (e.g., "Listen" in "DVB-T2 via satellite", then "By satellite" from the same menu). It yields now,
		synchronously, like a zap: DAB+ / DVB-T2 controllers (Hds/DabT2/imagine.inainte_de_scanare) and DVB-T2 / DAB+
		scans that still hold the carrier (Screens/ScanerSatelit.elibereaza_cautarile; unloaded = no scan). Only on
		a satellite tuner; an error here does not reach the scan."""
		if not self.hdsTunerSatelit(self.feid):
			return
		try:
			from Hds.DabT2 import imagine as hds_imagine
			hds_imagine.inainte_de_scanare(_("Tunerul a fost dat căutării de canale."))
		except Exception as e:
			print("[ServiceScan] tunerul pentru cautare (DAB+ / DVB-T2): %r" % (e,))
		scaner = sys.modules.get("Screens.ScanerSatelit")
		elibereaza = getattr(scaner, "elibereaza_cautarile", None)
		if elibereaza is not None:
			try:
				elibereaza()
			except Exception as e:
				print("[ServiceScan] tunerul scanarii DVB-T2 / DAB+: %r" % (e,))

	def hdsCineTineTunerul(self):
		"""Pass could not start: who still holds the tuner, told to the user in the row at the end, or None (then general
		phrase remains). Only what the image knows for sure, from memory: a DVB-T2 / DAB+ scan via satellite, a
		DVB-T2 / DAB+ stream (controllers from Hds/DabT2), who took the tuner via the common coordinator (Signal finder,
		antenna rotation), local server 8001 sessions. The enigma2 log also keeps tuner state (hdsJurnalTuner)."""
		self.hdsJurnalTuner()
		if not self.hdsTunerSatelit(self.feid):
			return None
		felul = {"t2": "DVB-T2", "dab": "DAB+"}
		fel = None
		cautare = getattr(sys.modules.get("Screens.ScanerSatelit"), "cautarea_cu_tuner", None)
		if cautare is not None:
			try:
				fel = cautare()
			except Exception as e:
				print("[ServiceScan] scanarea care tine tunerul: %r" % (e,))
		if fel in felul:
			return _("Tunerul e încă ținut de scanarea %s prin satelit. Ieși cu EXIT și caută din nou.") % felul[fel]
		cine = None
		try:
			from Hds.DabT2 import imagine as hds_imagine
			cine = hds_imagine.cine_tine_tunerul()
		except Exception as e:
			print("[ServiceScan] cine tine tunerul: %r" % (e,))
		if cine in felul:
			return _("Tunerul e încă ținut de un flux %s prin satelit. Ieși cu EXIT și caută din nou.") % felul[cine]
		nume = self.hdsDetinator()
		if nume:
			return _("Tunerul e folosit acum de %s. Oprește-l, apoi încearcă din nou.") % nume
		if cine == "8001":
			return _("Tunerul e folosit acum de un flux cerut pe portul 8001 al receptorului (Stream Relay sau alt "
				"aparat din rețea). Oprește-l, apoi caută din nou.")
		return None

	@staticmethod
	def hdsDetinator():
		"""Name of the one holding the satellite tuner via the common DAB+ / DVB-T2 coordinator (Hds/DabT2/coordonator.py,
		in sys.modules under its fixed name: Signal finder, screen and motor check), or "". Read only: yielding
		here could start the program stopped by the motor check over the scan."""
		m = sys.modules.get("hdsatelit_hds_coordonator")
		detinator = getattr(getattr(m, "coordonator", None), "detinator", None)
		return str(getattr(detinator, "nume", "") or "") if detinator is not None else ""

	def hdsJurnalTuner(self):
		"""A row in the enigma2 log when the pass could not take the tuner: who holds it via coordinator, local
		server 8001 sessions, and core channel usage (eDVBResourceManager.getChannelUseCounts, when it exists). Raw
		channels (allocateRawChannel) do not appear in usages. Do not throw."""
		try:
			sesiuni = None
			try:
				from Hds.DabT2 import server8001
				s = server8001.obtine()
				sesiuni = s.stare().get("detalii") if s is not None else None
			except Exception:
				pass
			folosiri = None
			try:
				from enigma import eDVBResourceManager
				citire = getattr(eDVBResourceManager.getInstance(), "getChannelUseCounts", None)
				folosiri = list(citire()) if citire is not None else None
			except Exception:
				pass
			print("[ServiceScan] tunerul %s nu s-a putut lua: detinator=%r, sesiuni 8001=%r, folosirile canalelor=%r" % (
				self.feid, self.hdsDetinator() or None, sesiuni, folosiri))
		except Exception as e:
			print("[ServiceScan] starea tunerelor: %r" % (e,))

	def execEnd(self):
		self.hdsOcupat(False)
		self.scan.statusChanged.get().remove(self.scanStatusChanged)
		self.scan.newService.get().remove(self.newService)
		if not self.isDone():
			print("*** warning *** scan was not finished!")
			# Closed before the end (Exit, Stop from web): what was read so far, with "state": "stopped".
			self.hdsUltimaTrecere("oprita")

		del self.scan

	def isDone(self):
		return self.state == self.Done or self.state == self.Error

	def newService(self):
		if getattr(self, "hdsOperatorCriteriu", None) is not None:
			return  # Counting is done from the filtered result, at the end.
		self.hdsNumarInAsteptare = True
		newServiceName = self.scan.getLastServiceName()
		if self.typesKnown:
			tip = self.scan.getLastServiceType()
			if self.hdsLista is not None:
				if self.hdsLista.adauga(newServiceName, tip):
					self.hdsPuneRanduri()
			else:
				self.servicelist.addItem(newServiceName)
			self.countServiceType(tip, newServiceName)
		else:
			self.servicelist.addItem(newServiceName)
		self.lcd_summary.updateService(newServiceName)

	def destroy(self):
		# Direct close of covered screen, without new execBegin.
		if hasattr(self, "scan"):
			self.execEnd()

	# ---- HDSatelit: remaining time ----

	@staticmethod
	def transponderKey(transponder):
		"""What distinguishes one transponder from another, for backup counting and position."""
		if not transponder:
			return None, None
		tp_type = transponder.getSystem()
		if tp_type == iDVBFrontend.feSatellite:
			tp = transponder.getDVBS()
			return (tp_type, tp.orbital_position, tp.frequency, tp.polarisation, tp.symbol_rate), tp.orbital_position
		if tp_type == iDVBFrontend.feCable:
			tp = transponder.getDVBC()
			return (tp_type, tp.frequency, tp.symbol_rate), None
		if tp_type == iDVBFrontend.feTerrestrial:
			tp = transponder.getDVBT()
			return (tp_type, tp.frequency), None
		if tp_type == getattr(iDVBFrontend, "feATSC", 3):
			tp = transponder.getATSC()
			return (tp_type, tp.frequency), None
		return None, None

	def noteProgress(self, transponder):
		"""At each state change while scan is running (core sends it when moving to the next transponder):
		remembers when each transponder finished and how long it took."""
		now = time.monotonic()
		key, pos = self.transponderKey(transponder)
		if self.hasCounters:
			done = self.scan.getTranspondersDone()
			total = self.scan.getTranspondersTotal()
		else:
			if key is not None and key != self.fallbackKey:
				self.fallbackSeen += 1
				self.fallbackKey = key
			done = max(0, self.fallbackSeen - 1)
			total = max(len(self.scanList[self.run]["transponders"]), self.fallbackSeen)
		# Never reuse a previous lock (or failure) on a new tuning attempt.
		if (done, key) != getattr(self, "_hdsTinta", None):
			self._hdsTinta = (done, key)
			self._hdsSemnalLa = self._scanSignalAt = -100
		if done > self.passDone:
			finished = done - self.passDone
			# First transponder of the pass and the first on another satellite do not enter the average: during them
			# the antenna motor can rotate (USALS), sometimes a minute.
			if self.lastCompletion is not None and self.currentPos == self.lastCompletedPos:
				each = (now - self.lastCompletion) / finished
				self.durations.extend([each] * min(finished, ETA_SAMPLES))
				del self.durations[:-ETA_SAMPLES]
				self.passMeasured.extend([(self.currentPos, each)] * finished)
			self.lastCompletion = now
			self.lastCompletedPos = self.currentPos
			self.passDone = done
		self.passTotal = max(total, self.passDone)
		self.currentPos = pos
		if pos is not None:
			self.posSeen.add(pos)
		self.refreshEta(now)

	def futureTransponders(self):
		return sum(len(x["transponders"]) for x in self.scanList[self.run + 1:])

	def overallCounts(self):
		done = self.tpDoneBase + self.passDone
		total = self.tpDoneBase + self.passTotal + self.futureTransponders()
		return done, max(total, done)

	# ---- HDSatelit: time learned from previous scans (Components/HdsTimpCautare.py) ----

	def passPlan(self, run):
		"""[(key, position or None, how many transponders)] for the `run` pass, in order of first appearance
		of each position; once per pass."""
		if run not in self.plans:
			T = hdsTimpCautare()
			retea = bool(self.scanList[run]["flags"] & getattr(eComponentScan, "scanNetworkSearch", 0))
			plan, index = [], {}
			for tp in self.scanList[run]["transponders"]:
				kind = type(tp).__name__
				if kind.endswith("Satellite"):
					fel, pos = "sat", getattr(tp, "orbital_position", None)
				elif kind.endswith("Cable"):
					fel, pos = "cablu", None
				elif kind.endswith("Terrestrial"):
					fel, pos = "terestru", None
				elif kind.endswith("ATSC"):
					fel, pos = "atsc", None
				else:
					continue
				k = T.cheie(fel, pos, retea) if T is not None else fel
				if k not in index:
					index[k] = len(plan)
					plan.append([k, pos, 0])
				plan[index[k]][2] += 1
			self.plans[run] = [tuple(p) for p in plan]
		return self.plans[run]

	def learnedPerTransponder(self, run):
		"""Seconds per transponder learned for the `run` pass (average on its positions, by number of transponders); None
		without module."""
		T = hdsTimpCautare()
		if T is None:
			return None
		try:
			timpi = T.timpi()
			plan = self.passPlan(run)
			n = sum(c for _k, _p, c in plan)
			if not n:
				return T.PORNIRE_S["sat"]
			return sum(timpi.estimare(k)[0] * c for k, _p, c in plan) / n
		except Exception as e:
			print("[ServiceScan] timpii invatati: %r" % (e,))
			return None

	def hasMotor(self, run):
		if run not in self.motorRuns:
			try:
				from Components import HdsMotorTuner
				feid = self.scanList[run]["feid"]
				self.motorRuns[run] = any(slot == feid for slot, _nume in HdsMotorTuner.tunereCuMotor())
			except Exception:
				self.motorRuns[run] = False
		return self.motorRuns[run]

	def knownRotorPosition(self):
		try:
			from Components import HdsMotorTuner
			p = int(HdsMotorTuner.controlSec().hdsKnownRotorPosition(self.feid))
			return p if 0 <= p < 3600 else None
		except Exception:
			return None

	def motorSecondsLeft(self):
		"""Remaining antenna rotations (seconds), by learned motor speed: unreached positions of the current pass
		and those after, in order; unknown departure is not counted. Recalculated only when the pass, current
		position, or reached positions change."""
		T = hdsTimpCautare()
		if T is None:
			return 0.0
		cheie = (self.run, self.currentPos, len(self.posSeen))
		if self.motorCache is not None and self.motorCache[0] == cheie:
			return self.motorCache[1]
		total = 0.0
		model = None
		prev = self.currentPos if self.currentPos is not None else None
		for run in range(self.run, len(self.scanList)):
			if not self.hasMotor(run):
				continue
			if prev is None and run == self.run:
				prev = self.rotorStart
			for _k, pos, _c in self.passPlan(run):
				if pos is None or (run == self.run and pos in self.posSeen) or pos == prev:
					continue
				if prev is not None:
					model = model or T.modelMotor()
					total += T.secundeMutare(prev, pos, model) or 0.0
				prev = pos
		self.motorCache = (cheie, total)
		return total

	def learnPass(self):
		"""At the end of a pass: seconds measured per transponder are learned on their position key, then a write."""
		T = hdsTimpCautare()
		if T is None or not self.passMeasured:
			return
		try:
			timpi = T.timpi()
			chei = dict((p, k) for k, p, _c in self.passPlan(self.run))
			grupe = {}
			for pos, each in self.passMeasured:
				k = chei.get(pos) or (self.passPlan(self.run)[0][0] if self.passPlan(self.run) else None)
				if k is not None:
					grupe.setdefault(k, []).append(each)
			for k, secunde in grupe.items():
				print("[ServiceScan] %s: %d transpondere masurate, media invatata %s s" % (k, len(secunde), timpi.invata(k, secunde)))
			timpi.scrie_in_fundal()
		except Exception as e:
			print("[ServiceScan] invatarea timpilor: %r" % (e,))
		self.passMeasured = []

	def etaSeconds(self, now=None):
		"""Remaining seconds, rounded. From transponders measured now and from times learned in previous scans
		(Components/HdsTimpCautare.py, with start values), plus antenna rotations by learned motor speed; None only
		without measurements and without the time module."""
		learned = self.learnedPerTransponder(self.run)
		if not self.durations and learned is None:
			self.etaShown = None
			return None
		if now is None:
			now = time.monotonic()
		done, total = self.overallCounts()
		future = self.futureTransponders()
		remaining = max(total - done - future, 1)
		if self.durations and learned is not None:
			# The search pace now weighs more with each measured transponder.
			W = hdsTimpCautare().GREUTATE_INVATAT
			average = (sum(self.durations) + learned * W) / (len(self.durations) + W)
		elif self.durations:
			average = sum(self.durations) / len(self.durations)
		else:
			average = learned
		rest = 0.0
		for run in range(self.run + 1, len(self.scanList)):
			per = self.learnedPerTransponder(run)
			rest += (per if per is not None else average) * len(self.scanList[run]["transponders"])
		rest += self.motorSecondsLeft()
		anchor = self.lastCompletion if self.lastCompletion is not None else self.passStart
		# Between two transponders, the estimate decreases over time, but not below what the ones after the current
		# transponder would take; it recalculates from the new average at the next finished transponder.
		seconds = max(average * remaining + rest - (now - anchor), average * (remaining - 1) + rest, ETA_MIN)
		# A growth smaller than a step is not shown (otherwise 30 s -> 40 s -> 30 s at the rounding boundary);
		# a true growth (NIT brought new transponders, slower transponders) is shown.
		shown = self.etaShown
		if shown is not None and shown < seconds < shown + ETA_STEP:
			return shown
		self.etaShown = int((seconds + ETA_STEP / 2) // ETA_STEP * ETA_STEP) or ETA_MIN
		return self.etaShown

	def refreshEta(self, now=None):
		"""Called at every finished transponder and, from the screen, once every few hundred ms."""
		if self.isDone():
			return
		if self.transpondersLabel is not None:
			done, total = self.overallCounts()
			self.setLabel(self.transpondersLabel, _("Transponders: %d of %d") % (done, total) if total else "")
		if self.etaLabel is not None:
			seconds = self.etaSeconds(now)
			if seconds is None:
				self.setLabel(self.etaLabel, _("Time left: calculating"))
			else:
				self.setLabel(self.etaLabel, _("Time left: about %s") % durationText(seconds))

	@staticmethod
	def setLabel(label, text):
		if label.getText() != text:
			label.setText(text)

	# ---- HDSatelit: summary at the end ----

	def countServiceType(self, service_type, name=""):
		# SCN1312A: TV on the declared codec (Components/HdsCautareTv.type), nothing called HD without proof.
		counts = self.passTypeCounts
		kind = hdsFelul(service_type, name)
		if kind == "radio":
			counts["radio"] = counts.get("radio", 0) + 1
		elif kind == "date":
			counts["other"] = counts.get("other", 0) + 1
		else:
			counts["tv"] = counts.get("tv", 0) + 1
			if kind == "uhd":
				counts["uhd"] = counts.get("uhd", 0) + 1
				kind = "hevc"
			if kind not in ("mpeg2", "h264", "hevc"):
				kind = "nedeclarat"
			counts[kind] = counts.get(kind, 0) + 1

	def finishPass(self):
		if getattr(self, "hdsOperatorCriteriu", None) is not None:
			stare = self.hdsOperatorStare or {}
			if self.state == self.Done and not stare.get("filtrata"):
				self.state, self.errorcode = self.Error, 1
			if self.state == self.Done:
				if not self.confirmResults and self.scan.saveResults() != 0:
					self.state, self.errorcode = self.Error, 1
				self.passTypeCounts = dict.fromkeys(self.passTypeCounts, 0)
				for item in self.scan.getFoundServices():
					self.countServiceType(item[4], item[5])
			if self.state == self.Error or not stare.get("complet"):
				self.hdsOperatorMesaj = _("Căutare incompletă: lipsesc date de apartenență sau transpondere. Se păstrează numai canalele confirmate; lista existentă nu a fost golită.")
		if self.confirmResults and self.state == self.Done and self.scan not in self.pendingResults:
			self.pendingResults.append(self.scan)
			if self.firstResult is None:
				for item in self.scan.getFoundServices():
					if item[4] in SERVICE_TYPES_TV + SERVICE_TYPES_RADIO:
						self.firstResult = "1:0:%X:%X:%X:%X:%X:0:0:0:" % (item[4], item[0], item[2], item[3], item[1])
						break
		self.passFinished = True
		self.learnPass()
		# On error, the kernel does not write the pass channels to the list (insertInto is not called), so they are not counted.
		if self.state == self.Done:
			self.foundServices += self.scan.getNumServices()
			for kind, count in self.passTypeCounts.items():
				self.typeCounts[kind] = self.typeCounts.get(kind, 0) + count
		if self.hasCounters:
			done = self.scan.getTranspondersDone()
		elif self.state == self.Done:
			done = self.fallbackSeen
		else:
			done = max(0, self.fallbackSeen - 1)
		self.tpDoneBase += done
		self.tpTotalBase += max(self.passTotal, done)
		self.passDone = 0
		self.passTotal = 0
		if self.unavailableKnown:
			self.tpUnavailableBase += self.scan.getTranspondersUnavailable()
		if self.newServices is not None:
			if self.state == self.Error:
				new = 0 # On error, the kernel does not write anything to the channel list.
			elif hasattr(self.scan, "getNewServices"):
				new = self.scan.getNewServices()
			else:
				new = -1
			self.newServices = self.newServices + new if new >= 0 else None
		if self.state == self.Error:
			self.passErrors.append((self.run + 1, self.scanList[self.run]["feid"], self.errorText(self.errorcode)))
		# The result of the pass, before the page sees "done" in /api/scan-state (same call).
		self.hdsUltimaTrecere("terminata" if self.run == len(self.scanList) - 1 else None)
		# SCN1312A: final count of the pass from the list read just now for /api/scan-latest (without another read).
		if self.state == self.Done and getattr(self, "hdsLista", None) is not None:
			from Components.HdsCautareTv import aduna
			ultima = getattr(self.hdsUltima, "treceri", {}).get(self.run) if self.hdsUltima is not None else None
			self.hdsReimprospateaza(acum=True, servicii=ultima[1] if ultima is not None else None)
			if self.hdsNumarTrecere is not None:
				self.hdsNumarBaza = aduna(self.hdsNumarBaza, self.hdsNumarTrecere)
		self.hdsNumarTrecere = None

	# ---- HDSatelit: result of the last scan (Components/HdsScanareUltima.py, /api/scan-latest) ----

	def hdsUltimaIncepe(self):
		"""At the first pass: the new record takes the place of the previous one. At the next pass, its positions enter "positions";
		at a resumed pass (window hidden by another and shown again, when the kernel starts the pass from the beginning), the
		search is in progress again. Only if the kernel provides the list of read services; an error here does not reach
		the scan."""
		try:
			if self.hdsUltima is None:
				if not hasattr(self.scan, "getFoundServices") or not hasattr(self.scan, "getScannedTransponders"):
					return
				from Components import HdsScanareUltima
				self.hdsUltima = HdsScanareUltima.incepe(self.scanList)
				from Components import HdsCanaleMutate
				self.hdsMutareGeneratie = HdsCanaleMutate.incepe()
				return
			schimbat = False
			if self.hdsUltima.stare != "in_curs":
				self.hdsUltima.stare, self.hdsUltima.sfarsit = "in_curs", None
				schimbat = True
			if self.run + 1 > self.hdsUltima.rulate:
				self.hdsUltima.rulate = self.run + 1
				schimbat = True
			if schimbat:
				self.hdsUltima.publica()
		except Exception as e:
			print("[ServiceScan] rezultatul pentru web: %r" % (e,))

	def hdsUltimaTrecere(self, stare=None):
		"""What the current pass read (all services from SDT and tried transponders), from the core, before the
		scan object is deleted. `stare` "finished" or "stopped" ends the recording. Lamedb is not touched."""
		if self.hdsUltima is None:
			self.hdsIstoricSemnal(None, stare)
			return
		try:
			eroare = None
			try:
				transpondere = self.scan.getScannedTransponders()
				servicii = self.scan.getFoundServices()
			except Exception as e:
				print("[ServiceScan] lista scanarii: %r" % (e,))
				transpondere, servicii, eroare = [], [], "lista scanarii nu s-a putut citi"
			self.hdsIstoricSemnal(transpondere, stare)
			# Networks from NIT (ID, name, announced frequencies, channel numbers): only on a kernel that provides them;
			# without them, the record remains the previous one.
			retele = None
			if hasattr(self.scan, "getNetworks"):
				try:
					retele = self.scan.getNetworks()
				except Exception as e:
					print("[ServiceScan] retelele scanarii: %r" % (e,))
			if self.state == self.Error:
				eroare = "trecerea %d: %s" % (self.run + 1, self.Errors.get(getattr(self, "errorcode", 1), self.Errors[1]))
			if getattr(self, "hdsOperatorMesaj", ""):
				eroare = self.hdsOperatorMesaj
			self.hdsUltima.trecere(self.run, transpondere, servicii, eroare, retele)
			public_state = "asteapta_alegerea" if self.confirmResults and stare == "terminata" else stare
			if stare == "terminata" and getattr(self, "hdsOperatorMesaj", ""):
				public_state = "incompleta"
			corp = self.hdsUltima.publica(public_state)
			self.hdsFaraTv = corp.get("pozitii_fara_tv", [])
		except Exception as e:
			print("[ServiceScan] rezultatul pentru web: %r" % (e,))
			return
		if stare == "terminata":
			try:
				from Components.HdsCautareTv import alti_sateliti
				from Components.HdsGrade import pozitieOrbitala
				repere = getattr(getattr(self, "hdsInstantaneu", None), "repere", ())
				self.hdsAvertizariSatelit = [
					_("Antena pare îndreptată spre %(primit)s. Verifică setările pentru %(ales)s.") %
					{"primit": pozitieOrbitala(primit), "ales": pozitieOrbitala(ales)}
					for ales, primit in alti_sateliti(self.hdsUltima.treceri, repere, getattr(nimmgr, "transponders", {}))]
			except Exception as e:
				print("[ServiceScan] satellite check: %r" % (e,))
			if self.confirmResults:
				self.pendingNetwork = corp
				from Components import HdsRetele
				self.hdsRetele = HdsRetele.rezumat(corp)
			else:
				self.hdsPastreazaRetele(corp)
				self.hdsFluxuriDupaScanare()

		if stare in ("terminata", "oprita"):
			self.hdsSatbase(corp)
			if stare == "terminata" and not getattr(self, "confirmResults", False):
				getattr(self, "hdsCanaleMutate", lambda corp: None)(corp)

	def hdsCanaleMutate(self, corp):
		# Run both bouquet updates in order, only after the native result was saved.
		try:
			from Components import HdsCanaleMutate
			generatie = getattr(self, "hdsMutareGeneratie", None)
			if generatie is None:
				return
			servicii = ()
			if (corp.get("fel") in ("satelit/manual", "satelit/transponder")
					and self.scanList[0].get("hds_buchet_satelit") and not corp.get("eroare")
					and corp.get("stare") == "terminata" and self.state == self.Done):
				# Use the final namespaces even when saving was deferred or Last Scanned is off.
				scan = self.pendingResults[0] if self.pendingResults else self.scan
				servicii = [s[:5] for s in scan.getFoundServices() if s[4] in SERVICE_TYPES_TV + SERVICE_TYPES_RADIO]
			if servicii or HdsCanaleMutate.areNotate():
				HdsCanaleMutate.dupaScanare(corp, generatie, servicii)
		except Exception as e:
			print("[ServiceScan] buchetele cu referinte mutate: %r" % (e,))

	def hdsSatbase(self, corp):
		try:
			from Components import HdsSatbaseContributii
			HdsSatbaseContributii.dupa_scanare(corp)
		except Exception as error:
			print("[ServiceScan] SatBase: %s" % error)

	def signalText(self):
		if not showScanSignal() or self.isDone():
			return ""
		now = time.monotonic()
		if now - getattr(self, "_scanSignalAt", -100) < 1:
			return getattr(self, "_scanSignalText", "")
		self._scanSignalAt, self._scanSignalText = now, ""
		try:
			frontend = self.scan.getFrontend()
			if frontend is None:
				return ""
			status = {}
			frontend.getFrontendStatus(status)
			locked = bool(status.get("tuner_locked")) and status.get("tuner_state") != "TUNING"
			def percent(key):
				value = status.get(key)
				if not isinstance(value, (int, float)):
					return "?"
				return max(0, min(100, int(value * 100 // 65536))) if locked else 0
			self._scanSignalText = _("Signal quality: %s%%; level: %s%%") % (
				percent("tuner_signal_quality"), percent("tuner_signal_power"))
		except Exception as error:
			print("[ServiceScan] signal: %s" % error)
		return self._scanSignalText

	def hdsSemnal(self):
		"""One sample per second per multiplex. Return None while tuning or
		without a reliable reading. Only an explicit failure returns False."""
		try:
			if self.isDone():
				return None
		except AttributeError:
			return None            # Before CScan.doRun (state is set at search start).
		now = time.monotonic()
		if now - getattr(self, "_hdsSemnalLa", -100) < 1:
			return getattr(self, "_hdsSemnal", None)
		self._hdsSemnalLa, self._hdsSemnal = now, None
		try:
			frontend = self.scan.getFrontend()
			if frontend is not None:
				status = {}
				frontend.getFrontendStatus(status)
				state = status.get("tuner_state")
				if state == "FAILED":
					self._hdsSemnal = (0, 0, False)
					return self._hdsSemnal
				if state not in (None, "LOCKED") or not status.get("tuner_locked"):
					return None

				def procent(cheie):
					v = status.get(cheie)
					return max(0, min(100, int(v * 100 // 65536))) if isinstance(v, (int, float)) else 0
				self._hdsSemnal = (procent("tuner_signal_power"), procent("tuner_signal_quality"), True)
		except Exception as e:
			print("[ServiceScan] semnalul pentru panou: %r" % (e,))
		return self._hdsSemnal

	def keepResults(self):
		if not self.isDone() or self.confirmResolved:
			return False
		for scan in self.pendingResults:
			if scan.saveResults() != 0:
				return False
		if self.pendingNetwork is not None:
			self.hdsPastreazaRetele(self.pendingNetwork)
			self.hdsFluxuriDupaScanare()
		if getattr(self, "hdsUltima", None) is not None:
			corp = self.hdsUltima.publica("incompleta" if getattr(self, "hdsOperatorMesaj", "") else "terminata")
			self.hdsSatbase(corp)
			getattr(self, "hdsCanaleMutate", lambda corp: None)(corp)
		self.confirmResolved = True
		self.resultsKept = True
		self.pendingResults = []
		if getattr(self, "hdsTotalInitial", None):
			self.hdsComparaLista()
		return True

	def discardResults(self):
		if getattr(self, "hdsUltima", None) is not None:
			self.hdsUltima.publica("renuntata")
		self.confirmResolved = True
		self.pendingResults = []
		self.pendingNetwork = None

	def hdsFluxuriDupaScanare(self):
		"""At the end of the scan: DVB-T2 satellite streams with programs written in the list (30W) from the scanned
		positions rebuild their bouquet and carriers (Hds/DabT2/image.dupa_scanare), in the background. An error here does
		not reach the scan."""
		if any(x.get("hds_operator") is not None for x in self.scanList):
			return
		try:
			from Hds.DabT2 import imagine as hds_imagine
			hds_imagine.dupa_scanare([p for p in self.hdsCeAScanat()["pozitii"] if isinstance(p, int)])
		except Exception as e:
			print("[ServiceScan] fluxurile din satelit dupa scanare: %r" % (e,))

	def hdsIstoricSemnal(self, transpondere, stare=None):
		"""Transponders the tuner tuned to in the current pass enter the signal history
		(Components/HdsIstoricSemnal.noteaza_scanarea), and during a scan from the assistant or stopped before the end; at the
		end of the scan (`stare`) what is new is written once. None transponders: read now from the core, if it provides them.
		An error here does not reach the scan."""
		try:
			if transpondere is None:
				if not hasattr(self.scan, "getScannedTransponders"):
					return
				transpondere = self.scan.getScannedTransponders()
			from Components import HdsIstoricSemnal
			n = HdsIstoricSemnal.noteaza_scanarea(transpondere, sfarsit=stare is not None)
			if n:
				print("[ServiceScan] istoricul semnalului, trecerea %d: transpondere cu semnal %d" % (self.run + 1, n))
		except Exception as e:
			print("[ServiceScan] istoricul semnalului: %r" % (e,))

	def hdsPastreazaRetele(self, corp):
		"""At the end of the scan: networks read from NIT remain on the receiver (Components/HdsRetele.py, in /etc/enigma2):
		network list in operator number order, network name on the bar and in info. A scan without NIT changes
		nothing. A scan without network search (cable on one frequency, NIT read only for info) saw only the chosen
		multiplex: it merges with the previous network, it does not replace it. An error here does not reach the
		scan."""
		try:
			from Components import HdsRetele
			self.hdsRetele = HdsRetele.rezumat(corp)
			if self.hdsRetele:
				retea = getattr(eComponentScan, "scanNetworkSearch", 0)
				completa = any(x.get("flags", 0) & retea for x in self.scanList)
				chei = HdsRetele.actualizeaza(corp, completa=completa)
				print("[ServiceScan] retelele pastrate: %s" % (", ".join(chei) or "niciuna (fisierul nu s-a scris)"))
		except Exception as e:
			print("[ServiceScan] retelele scanarii: %r" % (e,))

	def hdsCeAScanat(self):
		"""What passed through this scan, for the question about tracks at the end
		(Screens/HdsCautareCanale.intreaba_dupa_scanare): {"positions": positions from the scan list, as in the channel
		index (orbital position in tenths, "cable", "terrestrial"), "transponders": the set (namespace, tsid, onid) of transponders
		that provided tables, or None when the core does not provide them}. After a cable scan, the question remains on
		cable, not the whole index, with antenna rotation to all satellites."""
		pozitii = set()
		for x in self.scanList[:self.run + 1]:
			for tp in x["transponders"]:
				kind = type(tp).__name__
				if kind.endswith("Satellite"):
					try:
						pozitii.add(int(tp.orbital_position) % 3600)
					except (AttributeError, TypeError, ValueError):
						pass
				elif kind.endswith("Cable"):
					pozitii.add("cablu")
				elif kind.endswith("Terrestrial"):
					pozitii.add("terestru")
				elif kind.endswith("ATSC"):
					pozitii.add("atsc")
		transpondere = None
		if self.hdsUltima is not None:
			try:
				from Components import HdsScanareUltima
				transpondere = set()
				for numar in sorted(self.hdsUltima.treceri):
					for t in self.hdsUltima.treceri[numar][0]:
						tp = HdsScanareUltima.transponder(t).get("tp")
						if tp:
							ns, tsid, onid = (int(v, 16) for v in tp.split(":"))
							transpondere.add((ns & 0xFFFFFFFF, tsid, onid))
			except Exception as e:
				print("[ServiceScan] transponderele scanarii: %r" % (e,))
				transpondere = None
		return {"pozitii": pozitii, "transpondere": transpondere}

	def scannedPlaces(self):
		"""Satellites (or cable, terrestrial) from the search list, in their order."""
		sats, places = [], []
		for x in self.scanList[:self.run + 1]:
			for tp in x["transponders"]:
				kind = type(tp).__name__
				if kind.endswith("Satellite"):
					name = satelliteName(tp.orbital_position)
					if name not in sats:
						sats.append(name)
				elif kind.endswith("Cable"):
					if _("Cable") not in places:
						places.append(_("Cable"))
				elif kind.endswith("Terrestrial"):
					if _("Terrestrial") not in places:
						places.append(_("Terrestrial"))
				elif kind.endswith("ATSC"):
					if "ATSC" not in places:
						places.append("ATSC")
		if sats and not places:
			return (_("Satellite: %s") if len(sats) == 1 else _("Satellites: %s")) % ", ".join(sats)
		if sats or places:
			return _("Reception: %s") % ", ".join(sats + places)
		return ""

	def hdsRandFaraTv(self):
		"""In a multi-position scan, the row with positions that the TV list will not show and why: no signal, radio
		only, or signal without any channel. None when all positions gave TV channels."""
		if not self.hdsFaraTv:
			return None
		try:
			from Components.HdsGrade import pozitieOrbitala
		except ImportError:  # on PC, in tests, Components is actually the module folder.
			from HdsGrade import pozitieOrbitala
		fara_semnal, radio, fara_canale = [], [], []
		for x in self.hdsFaraTv:
			nume = pozitieOrbitala(x["poz"]) or str(x["poz"])
			if x["radio"]:
				radio.append(_("%(pozitie)s (numai radio: %(numar)d)") % {"pozitie": nume, "numar": x["radio"]})
			elif x["prinse"]:
				fara_canale.append(nume)
			else:
				fara_semnal.append(nume)
		parti = []
		if fara_semnal:
			parti.append(_("%s (fără semnal)") % ", ".join(fara_semnal))
		parti.extend(radio)
		if fara_canale:
			parti.append(_("%s (cu semnal, dar fără canale)") % ", ".join(fara_canale))
		return _("Fără canale TV: %s") % "; ".join(parti)

	def hdsDiagnosticSemnal(self):
		"""Report a configured port only after a completed scan without a lock there."""
		randuri = []
		try:
			self._hdsPorturiFaraSemnal(randuri)
		except (AttributeError, KeyError, TypeError, ValueError, ImportError, OSError) as e:
			# Keep the measured port even when its optional signal history is unavailable.
			print("[ServiceScan] diagnosticul portului: %s" % e)
		return randuri

	def _hdsPorturiFaraSemnal(self, randuri):
		if self.state != self.Done or self.passErrors or self.hdsUltima is None:
			return
		from Components import HdsLnb
		fara, alocate, pe_pozitie = set(), set(), {}
		for numar, (tps, _servicii, eroare, _retele) in self.hdsUltima.treceri.items():
			if eroare or not 0 <= numar < len(self.scanList):
				continue
			slot = self.scanList[numar]["feid"]
			for tp in tps:
				if len(tp) >= 10 and tp[0] == 0 and isinstance(tp[1], int) and 0 <= tp[1] < 3600:
					pe_pozitie.setdefault((slot, tp[1]), []).append(bool(tp[5]))
		for (slot, poz), prinse in pe_pozitie.items():
				if any(prinse):
					continue
				vazute = set()
				while slot not in vazute:
					vazute.add(slot)
					model = HdsLnb.citeste(slot)
					if model["mod"] not in ("equal", "loopthrough", "satposdepends"):
						break
					cfg = HdsLnb._nimmanager().getNimConfig(slot)
					slot = int(HdsLnb._valoare(cfg, "connectedTo", -1))
				else:
					continue
				lnb = HdsLnb.lnbPentruSatelit(slot, poz, model=model)
				# An advanced LNB number is not a switch port number.
				if not lnb or lnb["diseqc"] != "1_0" or lnb["comanda"] not in ("AA", "AB", "BA", "BB"):
					continue
				port = ("AA", "AB", "BA", "BB").index(lnb["comanda"]) + 1
				cheie = (slot, poz, port)
				if cheie in fara:
					continue
				fara.add(cheie)
				for intrare in model["lnburi"]:
					if not intrare["toti"]:
						alocate.update(intrare["sateliti"])
				randuri.append(_("Nu vine semnal pe portul DiSEqC %(port)d (satelitul %(satelit)s): verifică antena, LNB-ul, cablul și setările portului.") % {
					"port": port, "satelit": satelliteName(poz)})
		if randuri:
			from Components import HdsIstoricSemnal
			istoric = HdsIstoricSemnal.istoric().rezumat()
			pozitii_fara = {p for _s, p, _port in fara}
			# Prefer previously received positions missing from the current switch setup.
			alte = sorted((x for x in istoric if x["pozitie"] not in pozitii_fara),
				key=lambda x: (x["pozitie"] in alocate, -x["ultima"]))
			if alte:
				randuri.append(_("Poți încerca un satelit pe care receptorul a avut semnal: %s.") %
					", ".join(satelliteName(x["pozitie"]) for x in alte[:4]))

	def hdsSecunde(self):
		"""Search duration, stopped at the end (showResult): the web page reads the summary afterwards, and the duration no longer increases."""
		gata = getattr(self, "hdsDurataFinala", None)
		return gata if gata is not None else time.monotonic() - self.startTime

	def hdsLocAfisat(self):
		"""The row with searched satellites (or cable, terrestrial), or "" when the network box says more (cable or
		terrestrial only, with read network)."""
		places = self.scannedPlaces()
		retea = self.hdsReteaPrincipala() if self.hdsAreCaseta() else None
		if places and not (retea is not None and retea.get("sistem") in ("cablu", "terestru") and
				all(x.get("sistem") in ("cablu", "terestru") for x in self.hdsRetele)):
			return places
		return ""

	def hdsCifre(self):
		"""Summary figures, for screen boxes and web page: channels (new), TV (on declared codec), radio, other services,
		transponders
		(no signal), duration and searched location. None when the search found no channels: then only the phrase
		explaining why (resultLines) remains. Unknown values are None (old kernel does not provide them)."""
		services = self.foundServices
		if not services or self.state != self.Done:
			return None
		c = self.typeCounts if self.typesKnown else None
		secunde = self.hdsSecunde() if self.startTime is not None else None
		return {
			"canale": services,
			"noi": self.newServices,
			"disparute": self.hdsNumarDisparute(),
			"tv": c["tv"] if c else None,
			"mpeg2": c.get("mpeg2", 0) if c else None,
			"h264": c.get("h264", 0) if c else None,
			"hevc": c.get("hevc", 0) if c else None,
			"uhd": c.get("uhd", 0) if c else None,
			"nedeclarat": c.get("nedeclarat", 0) if c else None,
			"radio": c["radio"] if c else None,
			"alte": c["other"] if c else None,
			"transpondere": self.tpDoneBase,
			"fara_semnal": self.tpUnavailableBase if self.unavailableKnown else None,
			"secunde": int(secunde) if secunde is not None else None,
			"durata": durationText(secunde) if secunde is not None else "",
			"loc": self.hdsLocAfisat(),
		}

	def hdsDisparute(self):
		"""SCN1312A: TV/radio channels from the previous list, from transponders that gave tables now, not found;
		[(name, type)] or None (previous list not read yet, kernel without scan lists). Once, at the end."""
		if getattr(self, "hdsDisparuteCalc", False):
			return self.hdsDisparuteLista
		inst = getattr(self, "hdsInstantaneu", None)
		vechi = getattr(inst, "date", None) if inst else None
		if vechi is None or getattr(self, "hdsUltima", None) is None or self.state != self.Done:
			return None
		try:
			from Components.HdsCautareTv import disparute
			tps, svs = [], []
			for numar in sorted(self.hdsUltima.treceri):
				tps.extend(self.hdsUltima.treceri[numar][0])
				svs.extend(self.hdsUltima.treceri[numar][1])
			self.hdsDisparuteLista = disparute(vechi, tps, svs)
		except Exception as e:
			print("[ServiceScan] disparute: %r" % (e,))
			self.hdsDisparuteLista = None
		self.hdsDisparuteCalc = True
		return self.hdsDisparuteLista

	def hdsNumarDisparute(self):
		lista = self.hdsDisparute()
		return len(lista) if lista is not None else None

	def hdsTextCodecuri(self, scurt=False):
		""""Video, by declared type: MPEG-4 (H.264): 120 · HEVC (H.265): 9 (4K: 2) · undeclared type: 300" or "". short:
		"Video: H.264 120 · HEVC 9 (4K 2) · undeclared 300" (screen, when the long form does not fit)."""
		try:
			from Components.HdsCautareTv import text_codecuri
		except ImportError:
			return ""
		t = text_codecuri(self.typeCounts, scurt=scurt)
		if not t:
			return ""
		return _("Video") + u": " + t if scurt else _("Video, după tipul declarat: %s") % t

	@staticmethod
	def hdsTotalServicii():
		"""Total from DVB database, including unscanned positions. Don't reread lamedb on interface thread."""
		try:
			from enigma import eDVBDB
			return eDVBDB.getInstance().hdsNumarServicii()
		except (ImportError, AttributeError):
			return None  # older core

	def hdsComparaLista(self):
		"""Single comparison after saving all passes, including on manual retention."""
		vechi = self.hdsTotalInitial
		# Error on another tuner does not cancel already saved passes.
		erori = {nr for nr, feid, motiv in self.passErrors}
		if not any(x["flags"] & SCAN_REMOVE_SERVICES and nr not in erori for nr, x in enumerate(self.scanList, 1)):
			return
		acum = self.hdsTotalServicii()
		if acum is None:
			return
		# Also on multi-satellite receiver, loss of hundreds of services worth reporting.
		scadere = vechi - acum
		if scadere < 10 or (scadere < 100 and scadere * 5 < vechi):
			return
		mesaj = _("Numărul de servicii DVB a scăzut la %d (de la %d).") % (acum, vechi)
		if all(x["flags"] & SCAN_ONLY_FREE for x in self.scanList):
			mesaj += " " + _("S-au căutat doar canale necodate.")
		self.hdsSchimbareLista = mesaj

	def resultLines(self, faraCifre=False):
		"""Summary rows at the end. faraCifre: only what is not visible in the digit boxes (hdsCifre), for the
		screen that has them; otherwise all, as text (other skins, web page)."""
		if faraCifre and self.hdsCifre() is None:
			faraCifre = False
		lines = list(getattr(self, "hdsAvertizariSatelit", ()))
		if getattr(self, "hdsOperatorMesaj", ""):
			lines.append(self.hdsOperatorMesaj)
		if getattr(self, "hdsSchimbareLista", ""):
			lines.append(self.hdsSchimbareLista)
		services = self.foundServices
		done = self.tpDoneBase
		unavailable = self.tpUnavailableBase if self.unavailableKnown else None
		diagnostic = self.hdsDiagnosticSemnal()
		if self.state == self.Error and self.errorcode == 0 and not done:
			# Search did not even start: empty list or tuner could not be reserved.
			if not self.scanList[self.run]["transponders"]:
				lines.append(_("There were no transponders to scan."))
			elif self.hdsMotivTuner:
				# who holds the tuner, when the image knows (hdsCineTineTunerul), instead of the general phrase
				lines.append(self.hdsMotivTuner)
			else:
				lines.append(_("The tuner could not be used. It may be busy with a recording or not configured."))
		if self.state == self.Done and services == 0:
			# Put the actionable result first, including in the four-line background popup.
			if done == 0:
				lines.append(_("There were no transponders to scan."))
			elif unavailable is not None and unavailable >= done:
				lines.extend(diagnostic or [_("No transponder had a signal. Check the antenna, the LNB, the cable and the tuner settings (DiSEqC, motor).")])
				diagnostic = []
			elif unavailable is None:
				lines.append(_("No channels were found. Check the antenna and the tuner settings."))
			elif any(x["flags"] & SCAN_ONLY_FREE for x in self.scanList):
				lines.append(_("The transponders had a signal, but no free channels (the scan was for free channels only)."))
			else:
				lines.append(_("The transponders had a signal, but did not send any channels."))
		elif services and faraCifre:
			pass
		elif services:
			line = _("Channels found: %d") % services
			if self.newServices is not None:
				line += ", " + _("new: %d") % self.newServices
			gone = self.hdsNumarDisparute()
			if gone:
				line += ", " + _("dispărute: %d") % gone
			lines.append(line)
			if self.typesKnown:
				c = self.typeCounts
				line = _("TV: %d") % c["tv"] + ", " + _("radio: %d") % c["radio"]
				if c["other"]:
					line += ", " + _("other services: %d") % c["other"]
				lines.append(line)
		if services and self.typesKnown and self.state == self.Done:
			# SCN1312A: DECLARED codec of TV channels, whole row (and below boxes: does not fit in TV box).
			video = self.hdsTextCodecuri()
			if video:
				lines.append(video)
		if (done or self.state == self.Done) and not faraCifre:
			line = _("Transponders scanned: %d") % done
			if unavailable is not None:
				line += ", " + _("without signal: %d") % unavailable
			lines.append(line)
		fara_tv = self.hdsRandFaraTv()
		if fara_tv:
			lines.append(fara_tv)
		lines.extend(diagnostic)
		# For cable and terrestrial, the network box says more than "Reception: Cable" (and leaves room for enlarged text).
		places = self.hdsLocAfisat()
		if places and not faraCifre:
			lines.append(places)
		if self.startTime is not None and (done or self.state == self.Done) and not faraCifre:
			lines.append(_("Duration: %s") % durationText(self.hdsSecunde()))
		if len(self.scanList) > 1:
			for (number, feid, reason) in self.passErrors:
				lines.append(_("Pass %d, tuner %d: %s") % (number, feid, reason))
		if not self.hdsAreCaseta():
			# Screen without network box (other skin): network found in summary rows.
			texte = self.hdsTexteRetea()
			if texte is not None:
				lines.append(_("Rețeaua: %s") % texte["nume"])
				lines.extend(x for x in texte["date"].split("\n") if x)
		return lines

	# ---- HDSatelit: network found (Components/HdsRetele.py) ----

	def hdsAreCaseta(self):
		"""The screen has the network box (HDSatelit skin): name label with attributes from the skin."""
		nume = self.networkCard.get("nume")
		return nume is not None and bool(getattr(nume, "skinAttributes", None))

	@staticmethod
	def hdsNumeRetea(r):
		return r.get("nume") or _("Rețeaua %d") % r.get("nid", 0)

	def hdsReteaPrincipala(self):
		"""Network in the box: the one with the most numbered channels, then the one with the most announced frequencies."""
		if not self.hdsRetele:
			return None
		return sorted(self.hdsRetele, key=lambda r: (-r.get("cu_numar", 0), -r.get("frecvente", 0)))[0]

	def hdsCaleLista(self, r):
		"""Where the network list is found in the channel list: Satellites › Cable › <network name>."""
		if r.get("sistem") == "cablu":
			loc = _("Cable")
		elif r.get("sistem") == "terestru":
			loc = _("Terrestrial")
		else:
			loc = satelliteName(r.get("poz", 0)) if r.get("poz") is not None else _("Satellite")
		return u" › ".join((_("Satellites"), loc, self.hdsNumeRetea(r)))

	def hdsTexteRetea(self):
		"""Network box texts found: {"title", "name", "data", "hint"} (data and hint on rows), or None when the
		scan did not read any network."""
		r = self.hdsReteaPrincipala()
		if r is None:
			return None
		randuri = [_("Frecvențe anunțate: %d") % r.get("frecvente", 0) + u" · " + _("ID rețea: %d") % r.get("nid", 0)]
		if r.get("cu_numar"):
			randuri.append(_("Canale cu numărul operatorului: %d") % r["cu_numar"] + " (" + _("TV: %d") % r.get("tv", 0) +
				", " + _("radio: %d") % r.get("radio", 0) + ")")
		indiciu = []
		if r.get("cu_numar"):
			indiciu.append(_("Lista în ordinea numerelor: %s") % self.hdsCaleLista(r))
		alte = [self.hdsNumeRetea(x) for x in self.hdsRetele if x is not r]
		if alte:
			indiciu.append(_("Alte rețele: %s") % (u", ".join(alte[:4]) + (u", …" if len(alte) > 4 else u"")))
		return {"titlu": _("Rețeaua operatorului"), "nume": self.hdsNumeRetea(r), "date": "\n".join(randuri),
			"indiciu": "\n".join(indiciu)}

	def hdsArataReteaua(self):
		"""Network box at the end of the scan: texts and, through the screen ("layout"), its place under the summary; without a network,
		the box remains hidden."""
		if not self.hdsAreCaseta():
			return
		texte = self.hdsTexteRetea()
		for cheie in ("titlu", "nume", "date", "indiciu"):
			eticheta = self.networkCard.get(cheie)
			if eticheta is not None:
				eticheta.setText(texte[cheie] if texte is not None else "")
		aseaza = self.networkCard.get("aseaza")
		if aseaza is not None:
			try:
				aseaza(texte is not None)
			except Exception as e:
				print("[ServiceScan] caseta retelei: %r" % (e,))

	def showResult(self):
		services = self.foundServices
		if getattr(self, "hdsTotalInitial", None) and not self.confirmResults:
			self.hdsComparaLista()
		if self.startTime is not None and getattr(self, "hdsDurataFinala", None) is None:
			self.hdsDurataFinala = time.monotonic() - self.startTime
		if self.etaLabel is not None:
			self.etaLabel.setText("")
		if self.transpondersLabel is not None:
			done, total = self.tpDoneBase, max(self.tpTotalBase, self.tpDoneBase)
			self.transpondersLabel.setText(_("Transponders: %d of %d") % (done, total) if done else "")
		if self.resultLabel is None or not getattr(self.resultLabel, "skinAttributes", None):
			# A skin without a result widget still has a status line and a web summary.
			if self.state == self.Error:
				self.text.setText(_("ERROR - failed to scan (%s)!") % self.errorText(self.errorcode))
			elif getattr(self, "hdsSchimbareLista", ""):
				self.text.setText(self.hdsSchimbareLista)
			elif getattr(self, "hdsAvertizariSatelit", None):
				self.text.setText(self.hdsAvertizariSatelit[0] + " " + _("%d services found!") % services)
			elif not services and not getattr(self, "hdsInFundal", False) and (diagnostic := self.hdsDiagnosticSemnal()):
				self.text.setText(" ".join(diagnostic))
				if self.resultLabel is not None:
					self.resultLabel.setText("\n".join(diagnostic))
			else:
				self.text.setText(_("scan done!") + ' ' + _("%d services found!") % services)
			return
		if self.state == self.Error:
			self.text.setText(_("ERROR - failed to scan (%s)!") % self.errorText(self.errorcode))
		elif services:
			self.text.setText(_("Scan finished successfully."))
		else:
			self.text.setText(_("Scan finished, no channels found."))
		self.resultLabel.setText("\n".join(self.resultLines()))
		# The summary takes the place of the list with the last found channels.
		self.servicelist.hide()
		self.hdsArataReteaua()
