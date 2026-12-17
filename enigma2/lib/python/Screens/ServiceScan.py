# Modificat de moneasoftware.com si hdsatelit.com, 2026
from .Screen import Screen
from Components.ServiceScan import ServiceScan as CScan, confirmScanResults, showScanSignal
from Components.ProgressBar import ProgressBar
from Components.Label import Label
from Components.Sources.StaticText import StaticText
from Components.ActionMap import ActionMap
from Components.FIFOList import FIFOList
from Components.Sources.FrontendInfo import FrontendInfo
from enigma import eTimer, ePoint, eSize

class ServiceScanSummary(Screen):
	# HDSatelit: numele de culoare dark era definit doar in vechiul data/skin.xml, care nu se
	# mai incarca (jurnalul de pe receptor: eSlider ... not applied); aici e valoarea lui, scrisa direct
	skin = """
	<screen position="0,0" size="132,64">
		<widget name="Title" position="6,4" size="120,42" font="Regular;16" transparent="1" />
		<widget name="scan_progress" position="6,50" zPosition="1" borderWidth="1" size="56,12" backgroundColor="#25062748" />
		<widget name="Service" position="6,22" size="120,26" font="Regular;12" transparent="1" />
	</screen>"""
	
	def __init__(self, session, parent, showStepSlider = True):
		Screen.__init__(self, session, parent)
		
		self["Title"] = Label(parent.title or "ServiceScan")
		self["Service"] = Label(_("Niciun serviciu"))
		self["scan_progress"] = ProgressBar()
		
	def updateProgress(self, value):
		self["scan_progress"].setValue(value)

	def updateService(self, name):
		self["Service"].setText(name)

class ServiceScan(Screen):

	# HDSatelit: semn ca se cauta. Pe receptorul real (motor USALS, 19.2E) procentul a stat
	# mult pe loc cat se misca antena si ecranul parea blocat. Widgetul scan_activity arata puncte care
	# cresc de la 1 la 3 cat timp merge cautarea; fiecare cadru incepe cu cel dinainte, deci punctele
	# nu se misca pe loc. La sfarsit se opresc si dispar; rezultatul din scan_state trece in locul lor.
	# Un singur eTimer, doar text (fara imagini, fara texte de tradus).
	ACTIVITY_FRAMES = ("\u2022", "\u2022 \u2022", "\u2022 \u2022 \u2022")
	ACTIVITY_INTERVAL = 400 # ms

	def ok(self):
		print("ok")
		if self["scan"].isDone():
			if getattr(self["scan"], "confirmResults", False):
				if not self["scan"].keepResults():
					from Screens.MessageBox import MessageBox
					self.session.open(MessageBox, _("The scan results could not be saved. Please try again."), type=MessageBox.TYPE_ERROR)
					return False
				ref = self["scan"].firstResult
				if ref and not self.hdsDabDupaTerestru():
					from enigma import eServiceReference
					self.session.nav.playService(eServiceReference(ref))
			continua = self.hdsDabDupaTerestru()
			self.close()
			if continua:
				from twisted.internet import reactor
				from Screens.HdsDabUsb import HdsDabUsb
				reactor.callLater(0, self.session.open, HdsDabUsb, cauta=True)
			return True

	def hdsDabDupaTerestru(self):
		"""Etapa separata, numai la alegerea utilizatorului si dupa rezultate pastrate."""
		from Components.config import config
		if not getattr(getattr(config.usage, "hds_dab_dupa_terestru", None), "value", False):
			return False
		scan = self.get("scan")
		if scan is None or not scan.isDone():
			return False
		try:
			return "terestru" in scan.hdsCeAScanat()["pozitii"] and not self.hdsDinAsistent()
		except (AttributeError, KeyError):
			return False
	
	def cancel(self, fundal=False):
		# SCN1312A: cu „Căutarea continuă în fundal” si canalul pe alt tuner, EXIT lasa cautarea sa mearga; ROSU o opreste
		if fundal and getattr(self, "hdsPoateInFundal", lambda: False)():
			self.hdsTreceInFundal()
			return
		if self.get("scan") is not None and getattr(self["scan"], "confirmResults", False):
			self["scan"].discardResults()
			if self._previousService is not None and getattr(self, "hdsCanalOprit", True):
				self.session.nav.playService(self._previousService)
		self.close()
		
	def __init__(self, session, scanList):
		Screen.__init__(self, session)
		
		self.scanList = scanList
		try:
			from Screens.HdsCautareCanale import noteaza_dupa_scanare
			noteaza_dupa_scanare(None)
		except Exception as e:
			print("[ServiceScan] oferta de piste: %s" % e)
		# HDSatelit: ecranul nu avea titlu (randul de sus ramanea gol); textul exista deja tradus
		self.setTitle(_("Service Scan"))

		try:
			self._previousService = self.session.nav.getCurrentlyPlayingServiceReference()
		except AttributeError:
			self._previousService = None
		# SCN1312A (0.8.2): canalul se opreste numai cand tunerul lui e al cautarii sau legat de el
		# (Components/HdsCautareTv.py); altfel merge mai departe, in fereastra din dreapta si in spate
		self.hdsFond = None
		self.hdsPanou = None
		self.hdsCanalOprit = False
		try:
			from Components.HdsCautareTv import hotarare
			from Components.NimManager import nimmanager
			opreste, self.hdsTunerCanal = hotarare(self.session.nav, nimmanager, scanList)
		except Exception as e:
			print("[ServiceScan] televizorul in timpul cautarii: %r" % (e,))
			opreste, self.hdsTunerCanal = True, None
		print("[ServiceScan] canalul de pe tunerul %r: %s" % (self.hdsTunerCanal, "oprit" if opreste else "merge mai departe"))
		if opreste:
			self.hdsOpresteCanalul()
		
		self["scan_progress"] = ProgressBar()
		self["scan_state"] = Label(_("scan state"))
		self["scan_activity"] = Label("")
		self["scan_signal"] = Label("")
		self.onLayoutFinish.append(self._layoutSignal)
		# HDSatelit: timpul ramas, transponderele (12 din 89) si rezumatul de la sfarsit
		self["scan_eta"] = Label("")
		self["scan_transponders"] = Label("")
		self["scan_result"] = Label("")
		self["network"] = Label()
		self["transponder"] = Label()
		# HDSatelit: caseta retelei gasite (Components/HdsRetele.py): numele retelei din semnal, frecventele anuntate,
		# canalele cu numarul operatorului; aratata la sfarsit, sub rezumat, numai cand scanarea a citit o retea
		self["scan_network_card"] = Label("")
		self["scan_network_heading"] = Label("")
		self["scan_network_name"] = Label("")
		self["scan_network_facts"] = Label("")
		self["scan_network_hint"] = Label("")
		self.onLayoutFinish.append(self.hdsAscundeReteaua)
		# HDSatelit: rezumatul de la sfarsit in casete (cifra mare, eticheta si randul mic), cand skinul le are;
		# scan_result ramane pentru ce nu intra in casete (erori, pozitii fara TV, indicii) si pentru alte skinuri
		for k in self.HDS_CIFRE:
			for parte in ("box", "num", "cap", "sub"):
				self["scan_%s_%s" % (parte, k)] = Label("")
		self["scan_place"] = Label("")
		self["scan_box_place"] = Label("")
		self["scan_hint_ok"] = Label("")
		# tasta albastra ca in celelalte ecrane (HdsCadru1240): semnul colorat apare numai cand are text
		self["key_blue"] = StaticText("")
		self["key_green"] = StaticText(_("Keep and play") if confirmScanResults() else "")
		self["key_red"] = StaticText(_("Discard") if confirmScanResults() else "")
		self.hdsRezultatWeb = None
		self.onLayoutFinish.append(self.hdsAscundeCifrele)

		self["pass"] = Label("")
		self["servicelist"] = FIFOList(len=10)
		self["FrontendInfo"] = FrontendInfo()
		
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
			{
				"ok": self.ok,
				"cancel": lambda: self.cancel(fundal=True),
				"green": self.ok,
				"red": self.cancel,
				"blue": self.hdsCitestePiste
			})

		# numele activityTimer, nu timer: subclasa DefaultServiceScan isi pune propriul self.timer
		self.activityStep = 0
		self.activityTimer = eTimer()
		self.activityTimer.callback.append(self.updateActivity)
		self.onClose.append(self.stopActivity)
		self.onClose.append(self.discardPendingResults)
		self.onClose.append(self.hdsPisteDupaScanare)
		self.onClose.append(self.hdsDupaCautare)

		self.onFirstExecBegin.append(self.doServiceScan)

	HDS_CIFRE = ("canale", "tv", "radio", "transp", "durata")
	HDS_CASETA = ("scan_network_card", "scan_network_heading", "scan_network_name", "scan_network_facts", "scan_network_hint")
	HDS_CASETA_JOS = 912      # sub ea linia de jos a ferestrei (HdsCadru1240)
	HDS_CASETA_SPATIU = 16    # intre rezumat si caseta, si marginea de sus/jos a casetei

	def hdsAscundeReteaua(self):
		# fundalul casetei: un dreptunghi (Pro) care cuprinde textele, sau o linie subtire deasupra lor (Clasic)
		card = self["scan_network_card"].instance
		self.hdsCasetaLinie = card is not None and card.size().height() <= 2
		for nume in self.HDS_CASETA:
			self[nume].hide()

	def hdsAseazaReteaua(self, arata):
		"""Caseta retelei pusa sub textul rezumatului (care are mai multe sau mai putine randuri, la orice marime a
		textului): titlul, numele, datele si indiciul unul sub altul, fiecare cat ii e textul; fundalul casetei
		cuprinde tot (la Clasic e numai linia de deasupra). Fara loc pana la marginea de jos, ultimele texte se strang."""
		if not arata:
			self.hdsAscundeReteaua()
			return
		from Components import HdsMarireText as MT
		rez = self["scan_result"].instance
		card = self["scan_network_card"].instance
		if rez is None or card is None:
			return
		x, w = card.position().x(), card.size().width()
		pad = self.HDS_CASETA_SPATIU
		y0 = rez.position().y() + MT.inaltimeText(rez) + pad
		y = y0 + pad
		for nume in self.HDS_CASETA[1:]:
			inst = self[nume].instance
			if inst is None:
				continue
			h = MT.inaltimeText(inst) if self[nume].getText() else 0
			h = max(0, min(h, self.HDS_CASETA_JOS - pad - y))
			inst.move(ePoint(inst.position().x(), y))
			inst.resize(eSize(inst.size().width(), max(1, h)))
			if h:
				self[nume].show()
				y += h + 4
			else:
				self[nume].hide()
		card.move(ePoint(x, y0))
		if not getattr(self, "hdsCasetaLinie", False):
			card.resize(eSize(w, max(1, min(y + pad - 4, self.HDS_CASETA_JOS) - y0)))
		self["scan_network_card"].show()

	def hdsAreCifre(self):
		"""Skinul are casetele cifrelor (atribute din skin pe cifra canalelor); altfel rezumatul ramane text."""
		return bool(getattr(self["scan_num_canale"], "skinAttributes", None))

	def hdsElementeCifre(self):
		for k in self.HDS_CIFRE:
			for parte in ("box", "num", "cap", "sub"):
				yield "scan_%s_%s" % (parte, k)
		yield "scan_place"
		yield "scan_box_place"
		yield "scan_hint_ok"

	def hdsAscundeCifrele(self):
		rez = self["scan_result"].instance
		if rez is not None:
			self.hdsRezultatLoc = (rez.position().x(), rez.position().y(), rez.size().width(), rez.size().height())
		for nume in self.hdsElementeCifre():
			self[nume].hide()

	@staticmethod
	def hdsTexteCifre(cifre):
		"""Textele casetelor, din cifrele rezumatului: {cheie: (cifra, eticheta, randul mic)}; None la o caseta fara
		valoare (nucleul nu da felurile canalelor, durata necunoscuta). Aceleasi pentru televizor si pagina web."""
		def numar(v):
			return "%d" % v if v is not None else "?"
		# SCN1312A: nimic numit HD fara dovada; codecurile declarate stau pe randul lor sub casete (resultLines), aici
		# numai 4K declarat (HEVC UHD, tipul 0x20)
		subtv = []
		if cifre.get("uhd"):
			subtv.append(_("4K: %d") % cifre["uhd"])
		texte = {
			"canale": (numar(cifre["canale"]), _("Canale găsite"), u" · ".join(t for t in (
				_("new: %d") % cifre["noi"] if cifre["noi"] is not None else "",
				_("dispărute: %d") % cifre["disparute"] if cifre.get("disparute") else "") if t)),
			"tv": (numar(cifre["tv"]), _("TV"), u" · ".join(subtv)),
			"radio": (numar(cifre["radio"]), _("Radio"), _("other services: %d") % cifre["alte"] if cifre["alte"] else ""),
			"transp": (numar(cifre["transpondere"]), _("Transpondere"),
				_("without signal: %d") % cifre["fara_semnal"] if cifre["fara_semnal"] is not None else ""),
			"durata": (cifre["durata"], _("Durata"), ""),
		}
		if cifre["tv"] is None:
			texte["tv"] = texte["radio"] = None
		if not cifre["durata"]:
			texte["durata"] = None
		return texte

	HDS_RAND_MIC_SPATIU = 14   # pixeli intre cifra mare (sau eticheta) si randul mic
	HDS_RAND_SPATIU = 8        # pixeli intre randul mic coborat sub cifra si randul de casete de sub el

	@staticmethod
	def hdsLocRandMic(xn, wn, xc, wc, ws, dreapta, spatiu=14, rtl=False):
		"""Unde sta randul mic al unei casete ca sa nu atinga cifra mare (Eduard 13.12 21:46: „1173” intra peste
		„HD: 352 · 4K: 9”), la orice numar de cifre si in orice limba. xn, wn: cifra mare (marginea din stanga, latimea
		textului); xc, wc: eticheta de sus; ws: latimea randului mic; dreapta: marginea din dreapta a casetei. In ordine:
		langa cifra (ca pana acum), pe randul etichetei, altfel sub cifra, pe toata latimea casetei (casetele de dedesubt
		coboara). rtl (araba): eticheta de sus e desenata la dreapta casetei, deci pe randul ei randul mic sta la stanga
		(cifrele raman la stanga, ca in captura de pe .133). -> (fel, x, latime): fel in "langa", "sus", "jos"."""
		if xn + wn + spatiu + ws <= dreapta:
			return "langa", xn + wn + spatiu, dreapta - (xn + wn + spatiu)
		if wc and xc + wc + spatiu + ws <= dreapta:
			if rtl:
				return "sus", xc, dreapta - wc - spatiu - xc
			return "sus", xc + wc + spatiu, dreapta - (xc + wc + spatiu)
		if not wc and xc + ws <= dreapta:
			return "sus", xc, dreapta - xc
		return "jos", xn, dreapta - xn

	def hdsAseazaCasetele(self):
		"""Randul mic al fiecarei casete pus unde nu atinge cifra mare (hdsLocRandMic, dupa textele de acum si fontul
		marit); cand unul coboara sub cifra, randul de casete de dedesubt si locul cautat coboara cat trebuie."""
		from Components import HdsMarireText as MT
		try:
			from Components.HdsMeniuColoane import esteRtl, limbaActuala
			rtl = esteRtl(limbaActuala())
		except Exception:
			rtl = False
		randuri = {}
		for k in self.HDS_CIFRE:
			box = self["scan_box_%s" % k].instance
			if box is not None:
				randuri.setdefault(box.position().y(), []).append(k)
		coborare = 0
		ordine = sorted(randuri)
		for i, y0 in enumerate(ordine):
			jos = 0
			for k in randuri[y0]:
				elemente = [self["scan_%s_%s" % (parte, k)] for parte in ("box", "num", "cap", "sub")]
				if coborare:
					for el in elemente:
						if el.instance is not None:
							el.instance.move(ePoint(el.instance.position().x(), el.instance.position().y() + coborare))
				num, cap, sub = elemente[1:]
				ni, ci, si = num.instance, cap.instance, sub.instance
				if ni is None or not num.getText():
					continue
				jos = max(jos, ni.position().y() + ni.size().height())
				text = sub.getText()
				if si is None or not text:
					continue
				try:
					dreapta = si.position().x() + si.size().width()
					ws = MT.latimeRand(si)
					wc = MT.latimeRand(ci) if ci is not None and cap.getText() else 0
					xc = ci.position().x() if ci is not None else ni.position().x()
					fel, x, w = self.hdsLocRandMic(ni.position().x(), MT.latimeRand(ni), xc, wc, ws, dreapta,
						self.HDS_RAND_MIC_SPATIU, rtl)
					h = si.size().height()
					if fel == "langa":
						y = si.position().y()
					elif fel == "sus":
						y = ci.position().y() + (ci.size().height() - h) // 2
					else:
						y = ni.position().y() + ni.size().height() + 2
						if ws > w:
							# nici pe toata latimea: pe doua randuri (intreg), nu taiat
							try:
								si.setNoWrap(0)
							except Exception:
								pass
							h *= 2
						jos = max(jos, y + h)
					si.move(ePoint(x, y))
					si.resize(eSize(max(1, w), h))
				except Exception as e:
					print("[ServiceScan] randul mic %s: %r" % (k, e))
			# urmatorul rand de casete (sau locul cautat) incepe sub tot ce e in randul acesta
			if i + 1 < len(ordine):
				urmator = ordine[i + 1] + coborare
			else:
				loc = self["scan_box_place"].instance or self["scan_place"].instance
				urmator = loc.position().y() + coborare if loc is not None else None
			if urmator is not None and jos and jos + self.HDS_RAND_SPATIU > urmator:
				coborare += jos + self.HDS_RAND_SPATIU - urmator
		if coborare:
			for nume in ("scan_box_place", "scan_place"):
				inst = self[nume].instance
				if inst is not None:
					inst.move(ePoint(inst.position().x(), inst.position().y() + coborare))

	def hdsCodecuriScurt(self, scan, rest, rez):
		"""SCN1312A: randul codecurilor in forma scurta pe televizor cand restul nu incape in locul ramas sub casete
		(germana, cifre mari: altfel derula). Pagina web pastreaza forma lunga."""
		try:
			from Components import HdsMarireText as MT
			lung = scan.hdsTextCodecuri() if hasattr(scan, "hdsTextCodecuri") else ""
			if not lung or lung not in rest or MT.inaltimeText(rez) <= rez.size().height():
				return
			scurt = scan.hdsTextCodecuri(scurt=True)
			self["scan_result"].setText("\n".join(scurt if r == lung else r for r in rest))
		except Exception as e:
			print("[ServiceScan] codecurile scurt: %r" % (e,))

	def hdsArataCifrele(self):
		"""La sfarsit, cand s-a gasit ceva si skinul are casetele: cifrele in casete, locul cautat pe randul lui, iar in
		scan_result numai randurile care nu se vad in casete, mutat sub ele. Pagina web primeste tot textul (hdsRezultatWeb)."""
		scan = self.get("scan")
		if scan is None or getattr(self, "hdsCifrePuse", False):
			return False
		self.hdsCifrePuse = True
		self.hdsRezultatWeb = [r for r in self["scan_result"].getText().split("\n") if r.strip()]
		self.hdsRezultatBaza = len(self.hdsRezultatWeb)
		cifre = scan.hdsCifre() if hasattr(scan, "hdsCifre") else None
		if cifre is None or not self.hdsAreCifre():
			return False

		texte = self.hdsTexteCifre(cifre)
		jos = None
		for k in self.HDS_CIFRE:
			t = texte.get(k)
			for parte, text in zip(("num", "cap", "sub"), t or ("", "", "")):
				self["scan_%s_%s" % (parte, k)].setText(text)
			if not t:
				continue
			for parte in ("box", "num", "cap", "sub"):
				self["scan_%s_%s" % (parte, k)].show()
		# SCN1312A: randul mic nu atinge cifra mare (la orice numar de cifre, in orice limba)
		self.hdsAseazaCasetele()
		for k in self.HDS_CIFRE:
			if not texte.get(k):
				continue
			for parte in ("box", "num", "sub"):
				inst = self["scan_%s_%s" % (parte, k)].instance
				if inst is not None:
					jos = max(jos or 0, inst.position().y() + inst.size().height())
		self["scan_place"].setText(cifre["loc"])
		loc = self["scan_place"].instance
		if cifre["loc"] and loc is not None:
			self["scan_place"].show()
			self["scan_box_place"].show()
			jos = max(jos or 0, loc.position().y() + loc.size().height())
		# restul randurilor, sub casete
		rest = scan.resultLines(faraCifre=True)
		self["scan_result"].setText("\n".join(rest))
		rez = self["scan_result"].instance
		loc0 = getattr(self, "hdsRezultatLoc", None)
		if rez is not None and loc0 is not None and jos is not None:
			# fara rest, eticheta goala sta lipita de casete, ca loc sa ramana casetei retelei (cablu)
			y = jos + self.HDS_CASETA_SPATIU if rest else jos
			rez.move(ePoint(loc0[0], y))
			rez.resize(eSize(loc0[2], max(1, loc0[1] + loc0[3] - y) if rest else 1))
			self.hdsCodecuriScurt(scan, rest, rez)
		# caseta retelei se aseaza din nou sub rezumatul mutat (si in asistent, unde hdsOfertaPiste nu ajunge)
		self.hdsAseazaReteaua(bool(getattr(scan, "hdsRetele", None)))
		return True

	# ---- SCN1312A: canalul in timpul cautarii

	def hdsOpresteCanalul(self):
		"""Opreste canalul pentru cautare si pune fondul negru sub ecran (fara cadrul inghetat al decodorului)."""
		self.session.nav.stopService()
		self.hdsCanalOprit = True
		self.hdsArataFondul(True)

	def hdsElibereazaCanalul(self):
		"""Chemat de Components/ServiceScan cand trecerea n-a putut lua tunerul: True daca a oprit ceva (se reia)."""
		if self.hdsCanalOprit:
			return False
		try:
			merge = self.session.nav.getCurrentlyPlayingServiceReference() is not None
		except AttributeError:
			merge = False
		if not merge:
			return False
		print("[ServiceScan] tunerul cautarii nu s-a putut lua cu canalul pornit: il opresc si reiau")
		self.hdsOpresteCanalul()
		return True

	def hdsArataFondul(self, arata):
		try:
			if arata:
				if self.hdsFond is None:
					from Screens.HdsEcranNegru import HdsEcranNegruFond
					self.hdsFond = self.session.instantiateDialog(HdsEcranNegruFond)
				self.hdsFond.show()
			elif self.hdsFond is not None:
				fond, self.hdsFond = self.hdsFond, None
				fond.hide()
				self.session.deleteDialog(fond)
		except Exception as e:
			print("[ServiceScan] fondul negru: %r" % (e,))

	def hdsDupaCautare(self):
		"""La orice iesire: fondul negru se scoate; canalul oprit de cautare porneste din nou, daca nu merge altul
		(OK cu rezultatele pastrate porneste primul canal gasit; ce porneste chematorul dupa inchidere are prioritate).
		Fara alte metode ale ecranului (probele copiaza numai ce e pus in onClose)."""
		for nume in ("hdsFond", "hdsPanou"):
			fereastra = getattr(self, nume, None)
			if fereastra is not None:
				setattr(self, nume, None)
				try:
					fereastra.hide()
					self.session.deleteDialog(fereastra)
				except Exception as e:
					print("[ServiceScan] %s: %r" % (nume, e))
		inainte = getattr(self, "_previousService", None)
		if not getattr(self, "hdsCanalOprit", False) or inainte is None:
			return
		try:
			if self.session.nav.getCurrentlyPlayingServiceReference() is None:
				self.session.nav.playService(inainte)
		except Exception as e:
			print("[ServiceScan] canalul de dinainte: %r" % (e,))

	def doServiceScan(self):
		caseta = {"titlu": self["scan_network_heading"], "nume": self["scan_network_name"], "date": self["scan_network_facts"],
			"indiciu": self["scan_network_hint"], "aseaza": self.hdsAseazaReteaua}
		self["scan"] = CScan(self["scan_progress"], self["scan_state"], self["servicelist"], self["pass"], self.scanList, self["network"], self["transponder"], self["FrontendInfo"], self.session.summary,
			eta=self["scan_eta"], transponders=self["scan_transponders"], result=self["scan_result"], networkCard=caseta)
		# tunerul n-a putut fi luat cu canalul pornit (o legatura pe care configurarea n-o arata): se opreste si se reia o data
		self["scan"].hdsElibereaza = self.hdsElibereazaCanalul
		self.activityStep = 0
		self["scan_activity"].setText(self.ACTIVITY_FRAMES[0])
		self.activityTimer.start(self.ACTIVITY_INTERVAL)
		self.hdsArataPanoul()
		self.hdsIndiciuFundal = False

	def hdsPoateInFundal(self):
		try:
			from Components.HdsCautareTv import poate_in_fundal
			from Components.config import config
			return poate_in_fundal(config.usage, self.get("scan"), getattr(self, "hdsCanalOprit", True), self.hdsDinAsistent())
		except Exception as e:
			print("[ServiceScan] cautarea in fundal: %r" % (e,))
			return False

	def hdsTreceInFundal(self):
		"""Ecranul se inchide, cautarea merge mai departe (Components/ServiceScan.hdsMutaInFundal); la sfarsit un mesaj."""
		scan = self["scan"]
		if self.active_components and scan in self.active_components:
			self.active_components.remove(scan)      # execEnd-ul ecranului ar opri cautarea
		del self["scan"]                              # si doClose ar sterge-o
		scan.hdsMutaInFundal()
		print("[ServiceScan] cautarea continua in fundal")
		try:
			from Tools import Notifications
			from Screens.MessageBox import MessageBox
			Notifications.AddPopup(text=_("Căutarea continuă în fundal. La sfârșit apare un mesaj cu rezultatul."),
				type=MessageBox.TYPE_INFO, timeout=5, id="HdsCautareFundalPornita")
		except Exception as e:
			print("[ServiceScan] mesajul cautarii in fundal: %r" % (e,))
		self.close()

	def hdsArataPanoul(self):
		"""Show the signal and service counts alongside the scan window."""
		try:
			if self.hdsPanou is None:
				from Screens.HdsPanouCautare import HdsPanouCautare
				self.hdsPanou = self.session.instantiateDialog(HdsPanouCautare)
			self.hdsActualizeazaPanoul()
			self.hdsPanou.show()
		except Exception as e:
			print("[ServiceScan] panoul din dreapta: %r" % (e,))
			self.hdsPanou = None

	def hdsTextePanou(self):
		scan = self.get("scan")
		if scan is None:
			return None
		try:
			from Screens.HdsPanouCautare import texte_panou
			gata = hasattr(scan, "state") and scan.isDone()
			return texte_panou(scan.hdsSemnal() if not gata and hasattr(scan, "hdsSemnal") else None,
				scan.hdsNumarare() if hasattr(scan, "hdsNumarare") else None, gata)
		except Exception as e:
			print("[ServiceScan] textele panoului: %r" % (e,))
			return None

	def hdsActualizeazaPanoul(self):
		if self.hdsPanou is not None:
			texte = self.hdsTextePanou()
			if texte is not None:
				self.hdsPanou.pune(texte)

	def _layoutSignal(self):
		self["scan_signal"].hide()
		if showScanSignal() and self["servicelist"].instance is not None:
			instance = self["servicelist"].instance
			position, size = instance.position(), instance.size()
			instance.move(ePoint(position.x(), position.y() + 40))
			instance.resize(eSize(size.width(), max(1, size.height() - 40)))

	def updateActivity(self):
		scan = self.get("scan")
		started = False
		try:
			done = scan is not None and scan.isDone()
			started = scan is not None
		except AttributeError: # starea se pune abia la pornirea cautarii (CScan.doRun)
			done = False
		if done:
			self.stopActivity()
			if getattr(self, "hdsPanou", None) is not None:
				self.hdsActualizeazaPanoul()
			if getattr(self, "hdsIndiciuFundal", False):
				self["scan_hint_ok"].setText("")
				self["scan_hint_ok"].hide()
			self.hdsArataCifrele()
			self.hdsOfertaPiste()
			self.hdsIndiciuT2()
			self.alignResult()
			return
		self.activityStep = (self.activityStep + 1) % len(self.ACTIVITY_FRAMES)
		self["scan_activity"].setText(self.ACTIVITY_FRAMES[self.activityStep])
		# timpul ramas scade si intre doua transpondere (textul se schimba doar din 10 in 10 s)
		if started:
			if not getattr(self, "hdsIndiciuFundal", True) and self.hdsPoateInFundal():
				self.hdsIndiciuFundal = True
				self["scan_hint_ok"].setText(_("EXIT: căutarea continuă în fundal. ROȘU: oprește căutarea."))
				self["scan_hint_ok"].show()
			self.hdsActualizeazaPanoul()
			scan.refreshEta()
			text = scan.signalText() if hasattr(scan, "signalText") else ""
			self["scan_signal"].setText(text)
			if text:
				self["scan_signal"].show()

	def stopActivity(self):
		self.activityTimer.stop()
		if "scan_activity" in self:
			self["scan_activity"].setText("")
		if "scan_signal" in self:
			self["scan_signal"].hide()

	def discardPendingResults(self):
		if self.get("scan") is not None and getattr(self["scan"], "confirmResults", False) and not self["scan"].confirmResolved:
			self["scan"].discardResults()

	def alignResult(self):
		# cand punctele stau pe acelasi rand, in fata starii (skinul HDSatelit), rezultatul final
		# trece in locul lor, aliniat cu randurile de deasupra, in loc sa ramana un gol in fata lui
		try:
			(ax, ay) = self["scan_activity"].getPosition()
			(sx, sy) = self["scan_state"].getPosition()
			if ay == sy and ax < sx:
				st = self["scan_state"].instance
				size = st.size()
				st.move(ePoint(ax, ay))
				st.resize(eSize(size.width() + sx - ax, size.height()))
		except AttributeError: # widget fara instanta
			pass

	def hdsPisteDupaScanare(self):
		# Iesirea pastreaza oferta pentru web. Citirea porneste numai la alegerea ALBASTRU.
		try:
			scan = self.get("scan")
			if scan is None or not scan.isDone():
				return
			if getattr(scan, "confirmResults", False) and not scan.resultsKept:
				return
			if self.hdsDinAsistent():
				return
			ceAScanat = getattr(scan, "hdsCeAScanat", None)
			scanat = ceAScanat() if ceAScanat is not None and getattr(scan, "foundServices", 0) else None
			from Screens.HdsCautareCanale import noteaza_dupa_scanare, intreaba_dupa_scanare
			noteaza_dupa_scanare(scanat)
			if getattr(self, "hdsCitesteLaInchidere", False) and getattr(scan, "foundServices", 0):
				intreaba_dupa_scanare(self.session, scanat=scanat)
		except Exception as e:
			print("[ServiceScan] pistele dupa scanare: %s" % e)

	def hdsOfertaPiste(self):
		scan = self.get("scan")
		if scan is not None and getattr(scan, "confirmResults", False) and not scan.confirmResolved:
			self["scan_hint_ok"].setText(_("OK / Green: keep and play. Red / EXIT: discard."))
			self["scan_hint_ok"].show()
			return
		if (getattr(self, "hdsOfertaPusa", False) or scan is None
				or not getattr(scan, "foundServices", 0) or self.hdsDinAsistent()):
			return
		self.hdsOfertaPusa = True
		self.hdsPisteDupaScanare()
		indiciu = _("ALBASTRU: citește pistele canalelor găsite. OK sau EXIT: revino la vizionare.")
		if self.hdsAreCifre() and self["scan_num_canale"].getText():
			# skinul cu casete: tasta albastra jos, ca buton, si OK/EXIT langa ea; pagina web pastreaza randul intreg
			self["key_blue"].setText(_("Citește pistele"))
			self["scan_hint_ok"].setText(_("OK sau EXIT: închide"))
			self["scan_hint_ok"].show()
		else:
			label = self["scan_result"]
			label.setText("\n".join([t for t in (label.getText(), indiciu) if t]))
		self.hdsAdaugaWeb([indiciu])
		self.hdsAseazaReteaua(bool(getattr(scan, "hdsRetele", None)))

	def hdsIndiciuT2(self):
		"""A35 (anestis1956, Cipru 39E): canalele DVB-T2 prin satelit stau in pachete T2-MI, pe care cautarea obisnuita nu
		le desface (gaseste cel mult serviciul purtator, fara nume). Dupa o cautare pe o pozitie care are operatori DVB-T2
		in data/operatori-satelit.json, un rand spune unde se gasesc; il vede si pagina web (scan_result). Unde fluxurile
		au programele stiute si transponderul lor s-a prins, ele intra singure in lista (Hds/DabT2/imagine.dupa_scanare,
		ca fluxurile Abertis), iar randul spune in ce buchet."""
		if getattr(self, "hdsIndiciuPus", False) or self.hdsDinAsistent():
			return
		self.hdsIndiciuPus = True
		try:
			scan = self.get("scan")
			ceAScanat = getattr(scan, "hdsCeAScanat", None) if scan is not None else None
			pozitii = set(p for p in ((ceAScanat() or {}).get("pozitii") or ()) if isinstance(p, int)) if ceAScanat else set()
			if not pozitii:
				return
			from Components.HdsOperatoriSatelit import operatori, nume_tara
			from Components.HdsGrade import pozitieOrbitala
			ops = [o for o in operatori("t2mi") if o.get("pozitie") in pozitii]
			# fluxurile cu programele stiute, pe un transponder prins acum, intra singure in lista (imagine.dupa_scanare)
			intra = {}
			if ops:
				from Hds.DabT2 import imagine as hds_imagine
				intra = hds_imagine.buchete_dupa_scanare(list(set(o["pozitie"] for o in ops)))

			def intra_singur(o):
				t = o.get("transponder") or {}
				return any(pol == t.get("pol") and abs(khz - int(t.get("frecventa") or 0)) <= 2000
					for khz, pol in (intra.get(o["pozitie"]) or {}).get("tp", []))
			pe, singure = {}, {}
			for o in ops:
				tara = nume_tara((o.get("tari") or ["?"])[0])
				d = singure if intra_singur(o) else pe
				if tara not in d.setdefault(o["pozitie"], []):
					d[o["pozitie"]].append(tara)
			randuri = []
			for p in sorted(set(pe) | set(singure)):
				if singure.get(p):
					randuri.append(_("Canalele DVB-T2 prin satelit de pe %s (%s) intră singure în lista de canale, în %s.")
						% (pozitieOrbitala(p) or p, ", ".join(singure[p]), ", ".join("„%s”" % b for b in intra[p]["buchete"])))
				rest = [t for t in pe.get(p, []) if t not in singure.get(p, [])]
				if rest:
					randuri.append(_("Pe %s sunt și canale DVB-T2 prin satelit (%s), pe care căutarea obișnuită nu le "
						"vede: Scanare > Satelit > DVB-T2 prin satelit.") % (pozitieOrbitala(p) or p, ", ".join(rest)))
			if randuri:
				label = self["scan_result"]
				label.setText("\n".join([t for t in [label.getText()] + randuri if t]))
				self.hdsAdaugaWeb(randuri)
		except Exception as e:
			print("[ServiceScan] randul DVB-T2 prin satelit: %s" % e)

	def hdsAdaugaWeb(self, randuri):
		if self.hdsRezultatWeb is not None:
			self.hdsRezultatWeb.extend(randuri)

	def hdsRezultatPentruWeb(self):
		"""Toate randurile rezumatului, ca text (pagina web, /api/scan-state), si cand televizorul le arata in casete."""
		if self.hdsRezultatWeb is not None:
			return list(self.hdsRezultatWeb)
		return [r for r in self["scan_result"].getText().split("\n") if r.strip()]

	def hdsCifrePentruWeb(self):
		"""Casetele rezumatului pentru pagina web, cu textele televizorului: {"casete": [{"cifra", "eticheta", "sub"}],
		"loc": randul satelitului, "rest": randurile care nu intra in casete}; None pana la sfarsit sau fara canale."""
		scan = self.get("scan")
		try:
			cifre = scan.hdsCifre() if scan is not None and scan.isDone() else None
		except AttributeError:
			return None
		if cifre is None:
			return None
		texte = self.hdsTexteCifre(cifre)
		casete = [{"cheie": k, "cifra": texte[k][0], "eticheta": texte[k][1], "sub": texte[k][2]}
			for k in self.HDS_CIFRE if texte.get(k)]
		toate = self.hdsRezultatPentruWeb()
		rest = scan.resultLines(faraCifre=True)
		# randurile adaugate de ecran (indiciul DVB-T2, tasta albastra) dupa rezumat
		baza = getattr(self, "hdsRezultatBaza", None)
		if baza is not None:
			rest = rest + toate[baza:]
		return {"casete": casete, "loc": cifre["loc"], "rest": rest}

	def hdsCitestePiste(self):
		scan = self.get("scan")
		if (scan is not None and scan.isDone() and getattr(scan, "foundServices", 0)
				and not self.hdsDinAsistent()):
			self.hdsCitesteLaInchidere = True
			self.close()

	def hdsDinAsistent(self):
		try:
			from Components.config import config
			if config.misc.firstrun.value:
				return True
		except (AttributeError, KeyError, ImportError):
			pass
		try:
			from Screens.Wizard import Wizard
		except ImportError:
			return False
		ecrane = [d for (d, _vizibil) in getattr(self.session, "dialog_stack", ())]
		return any(isinstance(d, Wizard) for d in ecrane)

	def createSummary(self):
		print("ServiceScanCreateSummary")
		return ServiceScanSummary
